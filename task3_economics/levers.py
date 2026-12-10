"""Compares cost levers on the same suite: one row per variant in a CSV, computed from the logs only.

    python task3_economics/levers.py --out task3_economics/results/levers.csv \
        baseline=task3_economics/logs/bench_luna_baseline,task3_economics/logs/bench_luna_baseline_run2 \
        prefix_stable=task3_economics/logs/bench_prefix_stable \
        prefix_breaker=task3_economics/logs/bench_prefix_breaker \
        mini_alone=task3_economics/logs/bench_mini_alone \
        cascade=task3_economics/logs/bench_cascade

Each argument is NAME=PATH[,PATH...]; a path is a run directory or a folder containing run directories.
Costs come from cost_report.build_report (pricing.json primary, billed cost_usd alongside). Definitions as in
cost_report.py: success = passed the check; total = T1 + T2 + T4. The first variant is the reference for the
relative columns.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cost_report import ROOT, analyse_task, build_report, find_runs, load_tasks  # noqa: E402


def variant_row(name: str, paths: list[str], pricing: dict) -> dict:
    rep = build_report(paths, pricing)
    tasks = [(t, analyse_task(t, pricing)) for run in find_runs(paths) for t in load_tasks(run)]
    calls = [r for _, a in tasks for r in a["rows"] if r["type"] == "call"]
    durations = [r["duration_s"] for r in calls]
    breaks = [(t["result"].get("policy_stats") or {}).get("prefix_breaks") for t, _ in tasks]
    policies = sorted({(t["result"].get("policy_stats") or {}).get("policy") or "full_replay" for t, _ in tasks})
    tot = rep["totals"]
    n = rep["tasks"]
    return {
        "variant": name, "policy": "+".join(policies), "runs": len(find_runs(paths)), "task_runs": n,
        "successes": rep["successful_tasks"], "success_rate": round(rep["successful_tasks"] / n, 3) if n else 0,
        "calls": tot["calls"], "prompt_tokens": tot["prompt_tokens"], "cached_prompt_tokens": tot["cached_prompt_tokens"],
        "cache_hit_rate_tokens": round(tot["cached_prompt_tokens"] / tot["prompt_tokens"], 4) if tot["prompt_tokens"] else 0,
        "cache_hit_rate_calls": round(tot["calls_with_cached_prefix"] / tot["calls"], 4) if tot["calls"] else 0,
        "prefix_breaks": sum(b for b in breaks if b is not None) if any(b is not None for b in breaks) else "",
        "completion_tokens": tot["completion_tokens"],
        "model_cost_pricing": round(tot["cost_pricing"], 6),
        "model_cost_billed": round(tot["billed_check"]["cost_usd_billed"], 6),
        "model_cost_per_success": round(rep["per_successful_task"]["model"], 6) if rep["successful_tasks"] else "",
        "total_cost_per_success": round(rep["per_successful_task"]["total"], 4) if rep["successful_tasks"] else "",
        "model_cost_per_task_run": round(tot["cost_pricing"] / n, 6) if n else "",
        "mean_task_wall_s": round(statistics.mean(a["wall_clock_s"] for _, a in tasks), 2),
        "mean_call_latency_s": round(statistics.mean(durations), 3) if durations else "",
        "median_call_latency_s": round(statistics.median(durations), 3) if durations else "",
        "mean_steps": round(statistics.mean(a["steps"] for _, a in tasks), 2),
        "models": "+".join(rep["models"]),
        **cascade_columns(tasks),
    }


def cascade_columns(tasks: list) -> dict:
    """Escalations of a cascade (result.json "cascade"), and whether they were needed according to
    measure_cascade.py (<task>/stage1_check.json, measured with the hidden check after the run)."""
    infos = [(t, t["result"].get("cascade")) for t, _ in tasks]
    if not any(info for _, info in infos):
        return {}
    escalated = [(t, info) for t, info in infos if info and info.get("escalated")]
    measured = {}
    for t, info in infos:
        path = t["dir"] / "stage1_check.json"
        if info and path.is_file():
            measured[t["dir"]] = json.loads(path.read_text(encoding="utf-8"))["stage1_success"]
    out = {"escalations": len(escalated)}
    if len(measured) == sum(1 for _, info in infos if info):
        out["escalations_needed"] = sum(1 for t, _ in escalated if not measured[t["dir"]])
        out["escalations_unneeded"] = sum(1 for t, _ in escalated if measured[t["dir"]])
        out["missed_failures"] = sum(1 for t, info in infos if info and not info.get("escalated")
                                     and not measured[t["dir"]])
        out["stage1_success_rate"] = round(sum(measured.values()) / len(measured), 3)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("variants", nargs="+", help="NAME=PATH[,PATH...]")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pricing", type=Path, default=ROOT / "pricing.json")
    args = parser.parse_args()
    pricing = json.loads(args.pricing.read_text(encoding="utf-8"))

    rows = []
    for spec in args.variants:
        name, _, paths = spec.partition("=")
        if not paths:
            raise SystemExit(f"expected NAME=PATH[,PATH...], got {spec!r}")
        rows.append(variant_row(name, [p for p in paths.split(",") if p], pricing))

    ref = rows[0]
    for row in rows:
        for key in ("model_cost_per_success", "mean_call_latency_s", "mean_task_wall_s"):
            if row[key] != "" and ref[key]:
                row[f"{key}_vs_{ref['variant']}"] = f"{row[key] / ref[key] - 1:+.1%}"

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)
    print(f"csv: {args.out}")


if __name__ == "__main__":
    main()
