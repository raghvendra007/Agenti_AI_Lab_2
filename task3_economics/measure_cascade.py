"""Measures a cascade run afterwards: was each escalation really needed?

    python task3_economics/measure_cascade.py runs/bench_full_replay_none_cascade_<stamp>_run1 [...] \
        --csv task3_economics/results/cascade_escalations.csv

The hidden check is used here only as a measuring instrument, after the run; the cascade never sees it.
For an escalated task, the stage-1 (cheap model) result is the copy the cascade kept in
<run>/workspace_stage1_<task>/: the hidden check (and the project tests, as in the suite's success check) runs on
it. For a task that was not escalated, the stage-1 result is the final result, already checked by the runner.

    needed      escalated, and the cheap result would have failed
    unneeded    escalated, but the cheap result would have passed (cost without benefit)
    missed      not escalated, and the cheap result failed (the signal let a failure through)

Writes <task>/stage1_check.json next to result.json (so it travels with the logs) and one CSV row per task run.
Run it on the run directories under runs/ (the workspaces are not copied into the submitted logs). On a copied
log folder without workspaces it reuses the stage1_check.json measured earlier, so the CSV can be rebuilt from
the logs alone:

    python task3_economics/measure_cascade.py task3_economics/logs/bench_cascade/* --csv ...
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mini_agent import checks  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    tasks = {t["id"]: t for t in checks.load_tasks("bench")}

    rows = []
    for run in args.runs:
        for result_path in sorted(run.glob("*/result.json")):
            result = json.loads(result_path.read_text(encoding="utf-8"))
            info = result.get("cascade")
            if not info:
                continue
            task_id = result["task_id"]
            stored = result_path.parent / "stage1_check.json"
            stage1_ws = run / f"workspace_stage1_{task_id}"
            if info["escalated"] and not stage1_ws.is_dir():
                if not stored.is_file():
                    raise SystemExit(f"{run.name}/{task_id}: no stage-1 workspace and no stage1_check.json")
                measured = json.loads(stored.read_text(encoding="utf-8"))  # measured earlier, from the workspace
                stage1_success = bool(measured["stage1_success"])
            elif info["escalated"]:
                check = checks.check_bench(tasks[task_id], stage1_ws)
                stage1_success = bool(check["success"])
                measured = {"stage1_success": stage1_success, "hidden_ok": check["hidden_ok"],
                            "project_tests_ok": check["project_tests_ok"], "detail": check["detail"][-300:]}
            else:
                stage1_success = bool(result["success"])
                measured = {"stage1_success": stage1_success, "same_as_final": True}
            if "measured_with" not in measured:
                measured["measured_with"] = "hidden check + project tests, after the run (not seen by the cascade)"
                stored.write_text(json.dumps(measured, indent=2), encoding="utf-8")
            escalated = info["escalated"]
            rows.append({"run": run.name, "task_id": task_id, "feedback": tasks[task_id]["feedback"],
                         "escalated": escalated, "signals": "+".join(info["signals"]),
                         "stage1_stop": info.get("stage1_stop_reason", ""), "stage1_success": stage1_success,
                         "final_success": bool(result["success"]),
                         "needed": escalated and not stage1_success,
                         "unneeded": escalated and stage1_success,
                         "missed": (not escalated) and not stage1_success})

    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for key in ("escalated", "needed", "unneeded", "missed", "stage1_success", "final_success"):
        print(f"{key:<15}{sum(r[key] for r in rows):>3} / {len(rows)}")
    print(f"csv: {args.csv}")


if __name__ == "__main__":
    main()
