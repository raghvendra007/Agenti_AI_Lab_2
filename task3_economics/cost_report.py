"""Cost report for Lab 2, Task 3: tokens, cache behaviour and cost of one or more runs, from the logs alone.

    python task3_economics/cost_report.py task3_economics/logs/bench_luna_baseline
    python task3_economics/cost_report.py runs/<run_dir> [more run dirs ...] --json report.json
    python task3_economics/cost_report.py task3_economics/logs/explore_p0 --timeline \
        --csv task3_economics/results/timeline.csv --plot task3_economics/results/timeline.png

A PATH is a run directory (task folders with llm.jsonl and result.json, optionally memory_llm.jsonl) or any
folder containing run directories; workspace_* folders are skipped.

Prices: pricing.json is the primary cost (tokens from the log x the shared prices, so groups stay comparable).
The gateway's billed usage.cost_usd is reported next to it as a check. Calls replayed from the local
.llm_cache are reported separately: they were not billed again, and their cost_usd is the original call's.

Components of a request (from the per-message token counts in llm.jsonl, local tiktoken estimates):
    tools        the tool schemas sent with the request
    system       the system prompt                      (Message.kind "system")
    task         the task prompt                        (kind "task")
    memory       memory and notes: kind "memory", plus tool results of notes_read/notes_write
    history      the agent's earlier turns: kind "assistant" (text + tool-call arguments) and "summary"
    observations tool results and nudges                (kind "observation", except notes tools)
    output       completion tokens as billed (includes hidden reasoning tokens)
Input components are scaled per call to the billed usage.prompt_tokens. The gateway's cached tokens are
allocated to the request prefix in this order: tools, then the messages in order (an approximation; the
provider decides where the cached prefix ends).

Definitions:
    attempt     one run of the agent loop on a task. An attempt starts at every log entry tagged step1 (a loop
                that calls Agent.run() again starts at step1 again).
    completed   every attempt that ran, whatever its stop reason (submitted, context_limit, max_steps, ...).
                Cost per completed task = cost / completed attempts.
    successful  a task whose result passed the suite's check. Cost per successful task = cost / successes.

The cost model has four terms. Each is marked measured or estimated:
    T1 model calls             measured: logged tokens x pricing.json (all models, memory backend included)
    T2 tool and infrastructure estimated: measured wall-clock time x compute_per_hour (time includes waiting
                               for the model, so this is an upper bound)
    T3 retries / failures      measured: T1+T2 spent on attempts that did not produce a success (failed
                               tasks, and earlier attempts of solved ones). Already part of T1+T2: shown, not
                               added again. Reported with the retry amplification factor
                               1/p = completed attempts per success (p = successes / completed attempts): the
                               attempts needed per success if failed tasks were retried until they pass
                               (independent attempts), and the extra T1+T2 that causes:
                               (1/p - 1) x mean T1+T2 per attempt, per success.
    T4 human verification      estimated: review_minutes_per_attempt for each submitted final output (one per
       and rework              task whose last attempt ended with submit; a context_limit or max_steps stop
                               has nothing to review) + rework_minutes_per_failed_task for each task that did
                               not pass the check (context_limit stops included), x engineer_per_hour.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_COMPONENTS = ["tools", "system", "task", "memory", "history", "observations"]
COMPONENTS = INPUT_COMPONENTS + ["output"]
NOTES_TOOLS = {"notes_read", "notes_write"}


# --------------------------------------------------------------------------------------------- loading

def find_runs(paths: list[str]) -> list[Path]:
    """Run directories below the given paths: folders whose subfolders hold an llm.jsonl."""
    runs: set[Path] = set()
    for p in paths:
        path = Path(p)
        if not path.exists():
            raise SystemExit(f"not found: {p}")
        for log in path.rglob("llm.jsonl"):
            if any(part.startswith("workspace") for part in log.relative_to(path).parts):
                continue
            runs.add(log.parent.parent.resolve())
    if not runs:
        raise SystemExit(f"no <task>/llm.jsonl found below {', '.join(paths)}")
    return sorted(runs)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_tasks(run: Path) -> list[dict]:
    tasks = []
    for task_dir in sorted(d for d in run.iterdir() if d.is_dir() and (d / "llm.jsonl").is_file()):
        result_path = task_dir / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
        tasks.append({"run": run.name, "task_id": task_dir.name, "dir": task_dir,
                      "entries": read_jsonl(task_dir / "llm.jsonl"), "result": result})
    return tasks


# ------------------------------------------------------------------------------------------ accounting

def prices_for(pricing: dict, model: str) -> tuple[float, float, float]:
    models = pricing["models"]
    if model not in models:
        raise SystemExit(f"model {model!r} is not in pricing.json (known: {', '.join(models)})")
    m = models[model]
    return m["input_per_1m"] / 1e6, m["cached_input_per_1m"] / 1e6, m["output_per_1m"] / 1e6


def tool_names_by_id(messages: list[dict]) -> dict[str, str]:
    return {c["id"]: c["function"]["name"] for m in messages for c in (m.get("tool_calls") or [])}


def component_of(message: dict, kind: str, names: dict[str, str]) -> str:
    if kind == "system":
        return "system"
    if kind == "task":
        return "task"
    if kind == "memory":
        return "memory"
    if kind in ("assistant", "summary"):
        return "history"
    if kind == "observation" and names.get(message.get("tool_call_id") or "") in NOTES_TOOLS:
        return "memory"
    if kind == "observation":
        return "observations"
    # no kind (a call your own code made with plain dicts): by role
    return {"system": "system", "assistant": "history", "tool": "observations"}.get(message.get("role"), "task")


def analyse_entry(entry: dict, pricing: dict, default_model: str | None) -> dict:
    """Per-component local tokens, billed tokens, cached tokens and pricing.json cost of one log entry."""
    messages = entry.get("messages") or []
    names = tool_names_by_id(messages)
    ordered: list[tuple[str, int]] = [("tools", entry.get("tools_tokens") or 0)]
    for i, mt in enumerate(entry.get("message_tokens") or []):
        message = messages[i] if i < len(messages) else {"role": mt.get("role")}
        ordered.append((component_of(message, mt.get("kind") or "", names), mt.get("tokens") or 0))

    local = defaultdict(int)
    for comp, tok in ordered:
        local[comp] += tok
    local_total = sum(local.values())

    is_call = entry.get("type") == "call"
    usage = entry.get("usage") or {}
    prompt = (usage.get("prompt_tokens") or 0) if is_call else 0
    cached = (usage.get("cached_prompt_tokens") or 0) if is_call else 0
    output = (usage.get("completion_tokens") or 0) if is_call else 0

    # scale local estimates to the billed prompt tokens; cached tokens cover the prefix
    scale = prompt / local_total if local_total else 0.0
    billed = defaultdict(float)
    billed_cached = defaultdict(float)
    left = float(cached)
    for comp, tok in ordered:
        b = tok * scale
        c = min(b, left)
        left -= c
        billed[comp] += b
        billed_cached[comp] += c

    model = entry.get("model") or default_model or ""
    cost = defaultdict(float)
    if is_call:
        p_in, p_cached, p_out = prices_for(pricing, model)
        for comp in INPUT_COMPONENTS:
            cost[comp] = (billed[comp] - billed_cached[comp]) * p_in + billed_cached[comp] * p_cached
        cost["output"] = output * p_out
        billed["output"] = output
    return {"type": entry.get("type"), "tag": entry.get("tag", ""), "model": model,
            "from_cache": bool(entry.get("from_cache")), "local": dict(local), "local_total": local_total,
            "prompt": prompt, "cached": cached, "output": output,
            "billed": dict(billed), "billed_cached": dict(billed_cached), "cost": dict(cost),
            "cost_total": sum(cost.values()), "cost_usd": usage.get("cost_usd") if is_call else None,
            "gateway_cache_hit": usage.get("gateway_cache_hit"), "duration_s": entry.get("duration_s") or 0.0,
            "context_limit": entry.get("context_limit")}


def analyse_task(task: dict, pricing: dict) -> dict:
    rows, attempt = [], 0
    for entry in task["entries"]:
        if entry.get("type") not in ("call", "refused"):
            continue
        if entry.get("tag") == "step1" or attempt == 0:
            attempt += 1
        row = analyse_entry(entry, pricing, None)
        row["attempt"] = attempt
        rows.append(row)
    result = task["result"]
    return {"run": task["run"], "task_id": task["task_id"], "rows": rows, "attempts": max(attempt, 1),
            "success": bool(result.get("success") or (result.get("check") or {}).get("success")),
            "stop_reason": result.get("stop_reason", "error" if not result else ""),
            "steps": result.get("steps", 0), "wall_clock_s": result.get("wall_clock_s", 0.0),
            "retries": sum(1 for e in task["entries"] if e.get("type") == "retry")}


def sum_rows(rows: list[dict]) -> dict:
    calls = [r for r in rows if r["type"] == "call"]
    out = {"calls": len(calls), "refused": sum(1 for r in rows if r["type"] == "refused"),
           "replayed_local_cache": sum(1 for r in calls if r["from_cache"]),
           "gateway_cache_hits": sum(1 for r in calls if r["gateway_cache_hit"]),
           "prompt_tokens": sum(r["prompt"] for r in calls), "cached_prompt_tokens": sum(r["cached"] for r in calls),
           "completion_tokens": sum(r["output"] for r in calls),
           "calls_with_cached_prefix": sum(1 for r in calls if r["cached"] > 0),
           "cost_pricing": sum(r["cost_total"] for r in calls),
           "components": {c: {"tokens": sum(r["billed"].get(c, 0) for r in calls),
                              "cached_tokens": sum(r["billed_cached"].get(c, 0) for r in calls),
                              "cost": sum(r["cost"].get(c, 0) for r in calls)} for c in COMPONENTS}}
    fresh = [r for r in calls if not r["from_cache"]]
    with_cost = [r for r in fresh if r["cost_usd"] is not None]
    out["billed_check"] = {"fresh_calls": len(fresh), "calls_without_cost_usd": len(fresh) - len(with_cost),
                           "cost_usd_billed": sum(r["cost_usd"] for r in with_cost),
                           "cost_pricing_same_calls": sum(r["cost_total"] for r in with_cost)}
    return out


def build_report(paths: list[str], pricing: dict) -> dict:
    infra = pricing["infrastructure"]
    tasks, memory_rows, memory_wall = [], [], 0.0
    runs = find_runs(paths)
    for run in runs:
        tasks += [analyse_task(t, pricing) for t in load_tasks(run)]
        for entry in read_jsonl(run / "memory_llm.jsonl"):
            if entry.get("type") == "call":
                memory_rows.append(analyse_entry(entry, pricing, None))
                memory_wall += entry.get("duration_s") or 0.0

    task_rows = [r for t in tasks for r in t["rows"]]
    totals = sum_rows(task_rows + memory_rows)
    memory = sum_rows(memory_rows)

    per_task = []
    for t in tasks:
        s = sum_rows(t["rows"])
        per_task.append({"run": t["run"], "task_id": t["task_id"], "success": t["success"],
                         "stop_reason": t["stop_reason"], "steps": t["steps"], "attempts": t["attempts"],
                         "calls": s["calls"], "prompt_tokens": s["prompt_tokens"],
                         "cached_prompt_tokens": s["cached_prompt_tokens"],
                         "completion_tokens": s["completion_tokens"], "cost_pricing": s["cost_pricing"],
                         "cost_billed": s["billed_check"]["cost_usd_billed"], "wall_clock_s": t["wall_clock_s"],
                         "retries": t["retries"]})

    n_tasks = len(tasks)
    n_completed = sum(t["attempts"] for t in tasks)  # every attempt that ran, context_limit stops included
    n_submitted = sum(1 for t in tasks if t["stop_reason"] == "submitted")  # final outputs a person reviews
    n_success = sum(1 for t in tasks if t["success"])
    n_failed = n_tasks - n_success
    hour = infra["engineer_per_hour"] / 60.0

    t1 = totals["cost_pricing"]
    wall = sum(t["wall_clock_s"] for t in tasks) + memory_wall
    t2 = wall / 3600.0 * infra["compute_per_hour"]

    # T3: spend on attempts that did not end in a solved task (part of T1 + T2)
    wasted_model, wasted_wall = 0.0, 0.0
    for t in tasks:
        for r in t["rows"]:
            if r["type"] == "call" and (not t["success"] or r["attempt"] < t["attempts"]):
                wasted_model += r["cost_total"]
        if not t["success"]:
            wasted_wall += t["wall_clock_s"]
        elif t["attempts"] > 1:  # wall time of earlier attempts: share of their call durations
            durations = [r["duration_s"] for r in t["rows"]]
            early = sum(r["duration_s"] for r in t["rows"] if r["attempt"] < t["attempts"])
            wasted_wall += t["wall_clock_s"] * (early / sum(durations) if sum(durations) else 0)
    t3 = wasted_model + wasted_wall / 3600.0 * infra["compute_per_hour"]

    # retry amplification: completed attempts per success, and the extra machine cost (T1 + T2) it causes
    p = n_success / n_completed if n_completed else 0.0
    amplification = 1 / p if p else None
    per_attempt = (t1 + t2) / n_completed if n_completed else 0.0
    extra_per_success = (amplification - 1) * per_attempt if amplification else None
    retry = {"definition": "1/p = completed attempts per success, p = successes / completed attempts; extra cost "
                           "= (1/p - 1) x mean T1+T2 per attempt, per success (attempts assumed independent)",
             "p_success_per_attempt": p, "amplification_1_over_p": amplification,
             "machine_cost_per_attempt": per_attempt,
             "machine_cost_per_success": per_attempt * amplification if amplification else None,
             "extra_cost_per_success": extra_per_success,
             "extra_cost_total": extra_per_success * n_success if extra_per_success is not None else None}

    reviewed = n_submitted
    review_cost = reviewed * infra["review_minutes_per_attempt"] * hour
    rework_cost = n_failed * infra["rework_minutes_per_failed_task"] * hour
    t4 = review_cost + rework_cost
    total = t1 + t2 + t4

    def per(x: float, n: int) -> float | None:
        return x / n if n else None

    return {
        "inputs": [str(r) for r in runs], "pricing": "pricing.json (primary); usage.cost_usd billed (check)",
        "definitions": {"completed": "every attempt that ran, whatever its stop reason (context_limit included)",
                        "successful": "a task whose result passed the suite's check",
                        "reviewed": "each submitted final output (one per task whose last attempt ended with "
                                    "submit); context_limit/max_steps stops have nothing to review",
                        "rework": "each task that did not pass the check, context_limit stops included"},
        "tasks": n_tasks, "completed_attempts": n_completed, "submitted_final_outputs": n_submitted,
        "successful_tasks": n_success, "failed_tasks": n_failed,
        "models": sorted({r["model"] for r in task_rows + memory_rows if r["type"] == "call"}),
        "totals": totals, "memory_backend": memory,
        "terms": {
            "T1_model_calls": {"cost": t1, "basis": "measured",
                               "how": "logged tokens x pricing.json, agent and memory-backend calls"},
            "T2_tools_infrastructure": {"cost": t2, "basis": "estimated",
                                        "how": f"measured wall clock {wall:.1f} s x compute_per_hour "
                                               f"{infra['compute_per_hour']} (upper bound: includes model latency)"},
            "T3_retries_failures": {"cost": t3, "basis": "measured", "included_in": "T1+T2 (not added again)",
                                    "how": "T1+T2 of attempts that did not produce a success",
                                    "retry_amplification": retry},
            "T4_human_verification_rework": {"cost": t4, "basis": "estimated",
                                             "review": review_cost, "rework": rework_cost,
                                             "how": f"{reviewed} submitted final outputs reviewed x "
                                                    f"{infra['review_minutes_per_attempt']} min + {n_failed} failed "
                                                    f"tasks x {infra['rework_minutes_per_failed_task']} min, at "
                                                    f"${infra['engineer_per_hour']}/h"},
            "total": total,
        },
        "per_completed_task": {"model": per(t1, n_completed), "total": per(total, n_completed)},
        "per_successful_task": {"model": per(t1, n_success), "total": per(total, n_success)},
        "per_task": per_task,
    }


# ----------------------------------------------------------------------------------------------- print

def money(x: float | None) -> str:
    return "n/a" if x is None else f"${x:.6f}" if abs(x) < 1 else f"${x:,.2f}"


def print_report(rep: dict) -> None:
    tot = rep["totals"]
    print(f"Runs: {len(rep['inputs'])}   tasks: {rep['tasks']}   completed attempts: {rep['completed_attempts']}   "
          f"submitted final outputs: {rep['submitted_final_outputs']}   successful: {rep['successful_tasks']}   "
          f"failed: {rep['failed_tasks']}   models: {', '.join(rep['models'])}")
    for name, text in rep["definitions"].items():
        print(f"  {name:<10} = {text}")

    print("\nCache")
    calls = tot["calls"] or 1
    print(f"  model calls                      {tot['calls']}  (+{tot['refused']} refused: context limit, not sent)")
    print(f"  replayed from local .llm_cache   {tot['replayed_local_cache']} ({tot['replayed_local_cache'] / calls:.0%})"
          f"   <- not new measurements")
    print(f"  gateway response-cache hits      {tot['gateway_cache_hits']}")
    pt = tot["prompt_tokens"] or 1
    print(f"  gateway prompt cache             {tot['calls_with_cached_prefix']} calls hit, "
          f"{tot['calls'] - tot['calls_with_cached_prefix']} missed; {tot['cached_prompt_tokens']:,} of "
          f"{tot['prompt_tokens']:,} prompt tokens cached ({tot['cached_prompt_tokens'] / pt:.1%})")

    print("\nTokens and cost per component (input scaled to billed prompt tokens; pricing.json)")
    print(f"  {'component':<13}{'tokens':>11}{'share':>8}{'cached':>9}{'cost':>13}{'share':>8}")
    tok_in = sum(tot["components"][c]["tokens"] for c in INPUT_COMPONENTS) or 1
    cost_all = tot["cost_pricing"] or 1
    for c in COMPONENTS:
        d = tot["components"][c]
        share = "" if c == "output" else f"{d['tokens'] / tok_in:.1%}"
        cached = "" if c == "output" else f"{d['cached_tokens'] / d['tokens']:.0%}" if d["tokens"] else "-"
        print(f"  {c:<13}{d['tokens']:>11,.0f}{share:>8}{cached:>9}{money(d['cost']):>13}{d['cost'] / cost_all:>8.1%}")
    print(f"  {'total':<13}{'':>11}{'':>8}{'':>9}{money(tot['cost_pricing']):>13}")
    if rep["memory_backend"]["calls"]:
        print(f"  of which memory backend calls (memory_llm.jsonl): {rep['memory_backend']['calls']} calls, "
              f"{money(rep['memory_backend']['cost_pricing'])}")

    bc = tot["billed_check"]
    diff = bc["cost_pricing_same_calls"] - bc["cost_usd_billed"]
    rel = diff / bc["cost_usd_billed"] if bc["cost_usd_billed"] else 0
    print("\nCheck against the gateway's billed cost (calls not replayed from .llm_cache)")
    print(f"  pricing.json {money(bc['cost_pricing_same_calls'])}   billed cost_usd {money(bc['cost_usd_billed'])}   "
          f"difference {diff:+.6f} ({rel:+.2%})   calls without cost_usd: {bc['calls_without_cost_usd']}")

    print("\nCost model")
    for key, term in rep["terms"].items():
        if key == "total":
            continue
        extra = f"  [{term['included_in']}]" if "included_in" in term else ""
        print(f"  {key:<30}{money(term['cost']):>14}  {term['basis']:<9} {term['how']}{extra}")
    print(f"  {'total (T1 + T2 + T4)':<30}{money(rep['terms']['total']):>14}")

    r = rep["terms"]["T3_retries_failures"]["retry_amplification"]
    amp = "n/a (no success)" if r["amplification_1_over_p"] is None else f"{r['amplification_1_over_p']:.3f}"
    print("\nRetry amplification (T3)")
    print(f"  definition: {r['definition']}")
    print(f"  p = {r['p_success_per_attempt']:.3f}   1/p = {amp} attempts per success")
    print(f"  T1+T2 per attempt {money(r['machine_cost_per_attempt'])}   per success "
          f"{money(r['machine_cost_per_success'])}   extra from retries {money(r['extra_cost_per_success'])} "
          f"per success, {money(r['extra_cost_total'])} in total")

    print("\nPer task (completed = every attempt that ran; successful = passed the check)")
    for label, key in (("per completed task", "per_completed_task"), ("per successful task", "per_successful_task")):
        print(f"  {label:<22} model {money(rep[key]['model']):>12}   total {money(rep[key]['total']):>12}")

    print(f"\n  {'task':<30}{'ok':>4}{'stop':>15}{'steps':>6}{'att':>4}{'calls':>6}{'prompt':>9}{'cached':>9}"
          f"{'out':>7}{'pricing':>12}{'billed':>12}{'wall s':>8}")
    for t in rep["per_task"]:
        print(f"  {t['task_id'][:29]:<30}{'OK' if t['success'] else '-':>4}{t['stop_reason']:>15}{t['steps']:>6}"
              f"{t['attempts']:>4}{t['calls']:>6}{t['prompt_tokens']:>9,}{t['cached_prompt_tokens']:>9,}"
              f"{t['completion_tokens']:>7,}{money(t['cost_pricing']):>12}{money(t['cost_billed']):>12}"
              f"{t['wall_clock_s']:>8.1f}")


# -------------------------------------------------------------------------------------------- timeline

def timeline(paths: list[str], pricing: dict, which: str) -> tuple[dict, list[dict]]:
    tasks = [analyse_task(t, pricing) for run in find_runs(paths) for t in load_tasks(run)]
    if which == "longest":
        # most model steps; ties broken by the largest context reached
        task = max(tasks, key=lambda t: (len(t["rows"]), max((r["local_total"] for r in t["rows"]), default=0)))
    else:
        matches = [t for t in tasks if t["task_id"] == which]
        if not matches:
            raise SystemExit(f"--timeline: no task {which!r} (have: {', '.join(t['task_id'] for t in tasks)})")
        task = matches[0]
    out = []
    for i, r in enumerate(task["rows"], start=1):
        row = {"index": i, "tag": r["tag"], "attempt": r["attempt"], "type": r["type"],
               **{f"{c}_tokens": r["local"].get(c, 0) for c in INPUT_COMPONENTS},
               "input_tokens_local": r["local_total"], "output_tokens": r["output"],
               "prompt_tokens_billed": r["prompt"], "cached_prompt_tokens": r["cached"],
               "cost_pricing": round(r["cost_total"], 8),
               "cost_usd_billed": r["cost_usd"] if r["cost_usd"] is not None else "",
               "context_limit": r["context_limit"] or ""}
        out.append(row)
    return task, out


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


# Categorical slots 1-7 of the dataviz reference palette, in fixed order (adjacent pairs validated for stacks).
SERIES = [("tools", "tool schemas", "#257de0"), ("system", "system prompt", "#f47230"),
          ("task", "task prompt", "#00b894"), ("memory", "memory / notes", "#f2a600"),
          ("history", "history (assistant turns)", "#ee7fac"), ("observations", "observations", "#008a17"),
          ("output", "output (billed)", "#6a4ce2")]


def plot(task: dict, rows: list[dict], path: Path, title: str) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        raise SystemExit("--plot needs matplotlib (pip install matplotlib)")
    x = list(range(1, len(rows) + 1))
    labels = [str(r["index"]) if r["type"] == "call" else f"{r['index']}\nrefused" for r in rows]
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=200)
    bottom = [0] * len(rows)
    for key, label, color in SERIES:
        vals = [r["output_tokens"] if key == "output" else r[f"{key}_tokens"] for r in rows]
        if not any(vals):
            continue
        ax.bar(x, vals, bottom=bottom, width=0.72, color=color, edgecolor="white", linewidth=1.0, label=label)
        bottom = [b + v for b, v in zip(bottom, vals)]
    for xi, r in zip(x, rows):
        if r["type"] == "refused":  # not sent: outline it so it doesn't read as a real call
            ax.bar([xi], [r["input_tokens_local"]], width=0.72, fill=False, edgecolor="#191919",
                   linewidth=1.0, linestyle="--")
    limit = next((r["context_limit"] for r in rows if r["context_limit"]), None)
    if limit:
        ax.axhline(limit, color="#666666", linewidth=1, linestyle=(0, (4, 3)))
        ax.text(0.6, limit, f" context limit {limit:,}", va="bottom", ha="left", fontsize=8, color="#666666")
    ax.set_xticks(x, labels, fontsize=7)
    ax.set_xlabel("model call (step)", fontsize=9, color="#191919")
    ax.set_ylabel("tokens", fontsize=9, color="#191919")
    ax.set_title(title, fontsize=10, color="#191919", loc="left")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#999999")
    ax.tick_params(colors="#666666", labelsize=7)
    handles, names = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], names[::-1], fontsize=7, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.text(0.01, 0.01, "Input: local tiktoken estimates as logged (the unit of the context limit). "
             "Output: billed completion tokens, incl. reasoning. Dashed outline: request not sent.",
             fontsize=6.5, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------- main

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", help="run directories, or folders that contain run directories")
    parser.add_argument("--pricing", type=Path, default=ROOT / "pricing.json")
    parser.add_argument("--json", type=Path, help="also write the full report as JSON")
    parser.add_argument("--timeline", nargs="?", const="longest", metavar="TASK_ID",
                        help="per-step token components of one task (default: the longest trajectory)")
    parser.add_argument("--csv", type=Path, help="with --timeline: write the steps as CSV")
    parser.add_argument("--plot", type=Path, help="with --timeline: write a stacked bar chart (PNG/SVG/PDF)")
    parser.add_argument("--title", help="with --plot: chart title")
    args = parser.parse_args()
    pricing = json.loads(args.pricing.read_text(encoding="utf-8"))

    if args.timeline:
        task, rows = timeline(args.paths, pricing, args.timeline)
        print(f"Timeline: {task['run']}/{task['task_id']}  ({len(rows)} entries, stop={task['stop_reason']}, "
              f"success={task['success']})")
        cols = ["index", "tag", "type"] + [f"{c}_tokens" for c in INPUT_COMPONENTS] + \
               ["input_tokens_local", "output_tokens", "prompt_tokens_billed", "cached_prompt_tokens"]
        print("  ".join(c.replace("_tokens", "") for c in cols))
        for r in rows:
            print("  ".join(str(r[c]) for c in cols))
        if args.csv:
            write_csv(rows, args.csv)
            print(f"csv:  {args.csv}")
        if args.plot:
            plot(task, rows, args.plot, args.title or f"Tokens per model call: {task['task_id']}")
            print(f"plot: {args.plot}")
        return
    if args.csv or args.plot:
        sys.exit("--csv and --plot need --timeline")

    report = build_report(args.paths, pricing)
    print_report(report)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\njson: {args.json}")


if __name__ == "__main__":
    main()
