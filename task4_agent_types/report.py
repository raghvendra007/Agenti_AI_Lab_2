"""Task 4 results table, computed from the raw logs (llm.jsonl), not from result.json.

Why the logs: Reflexion's critique calls are made outside super().run(), so they are in llm.jsonl but
not in result.json's token counts, and result.json's wall_clock_s for Reflexion covers only the last
attempt. Wall-clock here = first to last call timestamp of a task in llm.jsonl (all attempts).
Success = the hidden check in result.json (runner grading, never seen by the loop).

    python task4_agent_types/report.py            # writes results/summary.csv, results/per_task.csv
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOOPS = ["act_only", "thought_react", "reflexion"]


def task_log(llm: Path) -> dict:
    p = c = cached = calls = critiques = 0
    cost = 0.0
    times = []
    for line in llm.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("type") != "call":
            continue
        u = row.get("usage") or {}
        p += u.get("prompt_tokens") or 0
        c += u.get("completion_tokens") or 0
        cached += u.get("cached_prompt_tokens") or 0
        cost += u.get("cost_usd") or 0
        calls += 1
        critiques += "critique" in (row.get("tag") or "")
        times.append(datetime.fromisoformat(row["timestamp"]))
    wall = (max(times) - min(times)).total_seconds() if times else 0.0
    return {"prompt": p, "completion": c, "cached": cached, "cost": cost, "calls": calls,
            "critiques": critiques, "wall": wall}


def main() -> None:
    per_task, summary = [], []
    for loop in LOOPS:
        rows = json.loads((HERE / "results" / f"bench_{loop}.json").read_text())["rows"]
        run_dirs = sorted(d for d in (HERE / "logs" / loop).iterdir() if d.is_dir())
        assert len(run_dirs) == 2, f"{loop}: expected 2 run dirs, got {len(run_dirs)}"
        for r in rows:
            d = next(d for d in run_dirs if d.name.endswith(f"_run{r['run']}"))
            log = task_log(d / r["task_id"] / "llm.jsonl")
            trail = (r.get("policy_stats") or {}).get("reflexion", {}).get("trail", [])
            per_task.append({"loop": loop, "run": r["run"], "task": r["task_id"], "success": r["success"],
                             "stop": r["stop_reason"], "steps": r["steps"], **log,
                             "attempts": len(trail) or 1,
                             "attempt_steps": " ".join(str(a["steps"]) for a in trail),
                             "visible_checks_ok_last": trail[-1]["visible_checks_ok"] if trail else ""})
        mine = [t for t in per_task if t["loop"] == loop]
        n, ok = len(mine), sum(t["success"] for t in mine)
        cost = sum(t["cost"] for t in mine)
        prompt = sum(t["prompt"] for t in mine)
        summary.append({
            "loop": loop, "runs": 2, "tasks": n, "successes": ok,
            "success_run1": sum(t["success"] for t in mine if t["run"] == 1),
            "success_run2": sum(t["success"] for t in mine if t["run"] == 2),
            "mean_steps": round(sum(t["steps"] for t in mine) / n, 1),
            "prompt_tokens": prompt, "completion_tokens": sum(t["completion"] for t in mine),
            "cached_share": round(sum(t["cached"] for t in mine) / prompt, 3),
            "calls": sum(t["calls"] for t in mine), "critique_calls": sum(t["critiques"] for t in mine),
            "mean_wall_s": round(sum(t["wall"] for t in mine) / n, 1),
            "cost_usd": round(cost, 5), "cost_per_task_usd": round(cost / n, 5),
            "cost_per_success_usd": round(cost / ok, 5) if ok else "",
        })
    out = HERE / "results"
    for name, data in (("per_task.csv", per_task), ("summary.csv", summary)):
        with (out / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    for s in summary:
        assert s["success_run1"] + s["success_run2"] == s["successes"]
        print(s)


if __name__ == "__main__":
    main()
