"""Summarises the retry measurement (retry.py) from the logs: one row per variant in retry.csv, one row per
attempt in retry_attempts.csv.

    python task3_economics/retry_report.py \
        sequential=task3_economics/logs/retry_sequential independent=task3_economics/logs/retry_independent \
        --out task3_economics/results/retry.csv --attempts-out task3_economics/results/retry_attempts.csv

Success = the oracle (checks.check_bench: hidden test + project tests) passed on some attempt; pass@k = share of
task runs solved within the first k attempts. Costs: model cost from pricing.json (billed cost_usd alongside),
compute = wall clock x compute_per_hour, review = one review per SUBMITTED attempt, rework = one per task run
that failed all attempts (prices from pricing.json "infrastructure"). total = model + compute + review + rework.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cost_report import ROOT, analyse_task, find_runs, load_tasks  # noqa: E402


def mean(values: list) -> float | str:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 1) if values else ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("variants", nargs="+", help="NAME=PATH[,PATH...]")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--attempts-out", type=Path, required=True)
    parser.add_argument("--pricing", type=Path, default=ROOT / "pricing.json")
    args = parser.parse_args()
    pricing = json.loads(args.pricing.read_text(encoding="utf-8"))
    infra = pricing["infrastructure"]
    per_min = infra["engineer_per_hour"] / 60

    summary, detail = [], []
    for spec in args.variants:
        name, _, paths = spec.partition("=")
        runs = find_runs(paths.split(","))
        task_runs = [(run, t, analyse_task(t, pricing)) for run in runs for t in load_tasks(run)]
        max_attempts = 0
        succ_at = defaultdict(int)
        model = billed = wall = 0.0
        prompt = cached = completion = submitted = attempts = 0
        ctx_start, ctx_peak = defaultdict(list), defaultdict(list)
        tasks = set()
        for run, t, a in task_runs:
            retry = t["result"]["retry"]
            tasks.add(t["task_id"])
            max_attempts = max(max_attempts, retry["max_attempts"])
            if retry["success_attempt"]:
                succ_at[retry["success_attempt"]] += 1
            attempts += retry["attempts_used"]
            submitted += retry["submitted_attempts"]
            wall += t["result"]["wall_clock_s"]
            cost_by_attempt = defaultdict(float)
            billed_by_attempt = defaultdict(float)
            for r in a["rows"]:
                if r["type"] == "call":
                    cost_by_attempt[r["attempt"]] += r["cost_total"]
                    billed_by_attempt[r["attempt"]] += r["cost_usd"] or 0.0
            for att in retry["per_attempt"]:
                k = att["attempt"]
                prompt += att["prompt_tokens"]
                cached += att["cached_prompt_tokens"]
                completion += att["completion_tokens"]
                ctx_peak[k].append(att["peak_context_tokens"])
                if att.get("context_at_start") is not None:
                    ctx_start[k].append(att["context_at_start"])
                detail.append({"variant": name, "run": run.name, "task_id": t["task_id"], "attempt": k,
                               "stop_reason": att["stop_reason"], "steps": att["steps"],
                               "submitted": att["submitted"], "oracle_success": att["oracle_success"],
                               "hidden_ok": att["hidden_ok"], "project_tests_ok": att["project_tests_ok"],
                               "calls": att["calls"], "prompt_tokens": att["prompt_tokens"],
                               "cached_prompt_tokens": att["cached_prompt_tokens"],
                               "completion_tokens": att["completion_tokens"],
                               "context_at_start": att.get("context_at_start", ""),
                               "peak_context_tokens": att["peak_context_tokens"],
                               "model_cost_pricing": round(cost_by_attempt[k], 6),
                               "model_cost_billed": round(billed_by_attempt[k], 6),
                               "wall_clock_s": att["wall_clock_s"]})
            model += sum(cost_by_attempt.values())
            billed += sum(billed_by_attempt.values())

        n = len(task_runs)
        successes = sum(succ_at.values())
        failed = n - successes
        compute = wall / 3600 * infra["compute_per_hour"]
        review = submitted * infra["review_minutes_per_attempt"] * per_min
        rework = failed * infra["rework_minutes_per_failed_task"] * per_min
        total = model + compute + review + rework
        row = {"variant": name, "tasks": "+".join(sorted(tasks)), "runs": len(runs), "task_runs": n,
               "max_attempts": max_attempts, "successes": successes, "pass_at_max": round(successes / n, 3)}
        for k in range(1, max_attempts + 1):
            row[f"pass_at_{k}"] = round(sum(v for a, v in succ_at.items() if a <= k) / n, 3)
        for k in range(1, max_attempts + 1):
            row[f"successes_on_attempt_{k}"] = succ_at.get(k, 0)
        row.update({
            "attempts": attempts, "submitted_attempts": submitted, "failed_task_runs": failed,
            "prompt_tokens": prompt, "cached_prompt_tokens": cached, "completion_tokens": completion,
            "model_cost_pricing": round(model, 6), "model_cost_billed": round(billed, 6),
            "compute_cost": round(compute, 6), "review_cost": round(review, 2), "rework_cost": round(rework, 2),
            "total_cost": round(total, 2),
            "model_cost_per_success": round(model / successes, 6) if successes else "",
            "total_cost_per_success": round(total / successes, 2) if successes else "",
            "wall_clock_s_total": round(wall, 1), "wall_clock_s_per_task_run": round(wall / n, 1),
        })
        for k in range(1, max_attempts + 1):
            row[f"mean_context_at_start_attempt_{k}"] = mean(ctx_start[k])
            row[f"mean_peak_context_attempt_{k}"] = mean(ctx_peak[k])
        summary.append(row)

    for path, rows in ((args.out, summary), (args.attempts_out, detail)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            writer.writeheader()
            writer.writerows(rows)
    for row in summary:
        print(row)
    print(f"csv: {args.out}\ncsv: {args.attempts_out}")


if __name__ == "__main__":
    main()
