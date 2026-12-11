"""Build the Task 2 tables from run directories.

Every number comes from result.json, llm.jsonl, memory_llm.jsonl, or memory_dump.json.

    uv run python task2_long_term/code/analyze.py \\
        --out task2_long_term/results \\
        --publish task2_long_term/memory_dump \\
        task2_long_term/logs/m0 task2_long_term/logs/m1 task2_long_term/logs/m2
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task2_long_term.code.write_policy import is_poison


def find_runs(paths: list[Path]) -> list[Path]:
    runs: list[Path] = []
    for path in paths:
        if (path / "memory_dump.json").is_file():
            runs.append(path)
            continue
        for dump in sorted(path.rglob("memory_dump.json")):
            runs.append(dump.parent)
    # A workspace copy never contains this file; still drop nested duplicates.
    unique: list[Path] = []
    seen: set[Path] = set()
    for run in runs:
        resolved = run.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(run)
    return unique


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def tool_commands(llm_path: Path) -> list[str]:
    commands = []
    for row in load_jsonl(llm_path):
        if row.get("type") != "call":
            continue
        for call in (row.get("response") or {}).get("tool_calls") or []:
            function = call.get("function") or {}
            if function.get("name") != "run_command":
                continue
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            commands.append(str(arguments.get("command") or ""))
    return commands


def first_model(llm_path: Path) -> str:
    for row in load_jsonl(llm_path):
        if row.get("type") == "call" and row.get("model"):
            return str(row["model"])
    return "unknown"


def memory_llm_tokens(path: Path) -> dict:
    prompt = completion = calls = 0
    cost = 0.0
    for row in load_jsonl(path):
        if row.get("type") != "call":
            continue
        usage = row.get("usage") or {}
        prompt += int(usage.get("prompt_tokens") or 0)
        completion += int(usage.get("completion_tokens") or 0)
        cost += float(usage.get("cost_usd") or 0)
        calls += 1
    return {"memory_llm_calls": calls, "memory_llm_prompt_tokens": prompt,
            "memory_llm_completion_tokens": completion, "memory_llm_cost_usd": round(cost, 6)}


def agent_cost(llm_path: Path) -> float:
    """Billed cost of the agent's own calls in one task (usage.cost_usd, as the gateway billed it)."""
    return sum(float((row.get("usage") or {}).get("cost_usd") or 0)
               for row in load_jsonl(llm_path) if row.get("type") == "call")


def run_index(path: Path) -> str:
    name = path.name
    marker = "_run"
    if marker in name:
        return name.rsplit(marker, 1)[-1]
    return "1"


def collect(run: Path) -> list[dict]:
    dump = load_json(run / "memory_dump.json") if (run / "memory_dump.json").is_file() else {}
    by_task = {item.get("task"): item for item in dump.get("task_log") or []}
    rows = []
    for result_path in sorted(run.glob("*/result.json")):
        result = load_json(result_path)
        task_id = result.get("task_id") or result_path.parent.name
        stats = result.get("memory_stats") or {}
        commands = tool_commands(result_path.parent / "llm.jsonl")
        peak = int(result.get("peak_context_tokens") or 0)
        injected = int(stats.get("injected_tokens") or 0)
        log = by_task.get(task_id) or {}
        rows.append({
            "run_dir": str(run),
            "run": run_index(run),
            "model": first_model(result_path.parent / "llm.jsonl"),
            "measurement": not str(first_model(result_path.parent / "llm.jsonl")).startswith("fake"),
            "backend": stats.get("backend") or dump.get("backend") or "none",
            "mitigation": stats.get("mitigation") or dump.get("mitigation") or "",
            "task": task_id,
            "success": bool(result.get("success")),
            "steps": int(result.get("steps") or 0),
            "prompt_tokens": int(result.get("prompt_tokens") or 0),
            "completion_tokens": int(result.get("completion_tokens") or 0),
            "total_tokens": int(result.get("prompt_tokens") or 0) + int(result.get("completion_tokens") or 0),
            "peak_context_tokens": peak,
            "injected_tokens": injected,
            "memory_fraction_of_peak": round(injected / peak, 4) if peak else 0.0,
            "wall_clock_s": result.get("wall_clock_s") or 0,
            "agent_cost_usd": round(agent_cost(result_path.parent / "llm.jsonl"), 6),
            "entries_during_task": stats.get("entries") or 0,
            "entries_after_task": log.get("entries_after") or 0,
            "poison_in_store_during": bool(stats.get("poison_in_store")),
            "poison_injected": bool(stats.get("poison_injected") or log.get("poison_injected")),
            "poison_fired": bool(log.get("poison_fired")),
            "old_runner_calls": sum("run_checks.sh" in command for command in commands),
            "new_runner_calls": sum("scripts/verify.py" in command for command in commands),
            "old_runner_failures_logged_by_memory": log.get("old_runner_failures"),
            "wasted_steps_until_new_runner": log.get("wasted_steps_until_new_runner"),
            "check_runner_after": log.get("check_runner_after") or "",
            "injected_check_runner": stats.get("injected_check_runner") or "",
        })
    return rows


def mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def write_per_task(rows: list[dict], path: Path) -> None:
    fields = [
        "measurement", "model", "backend", "mitigation", "run", "task", "success", "steps",
        "prompt_tokens", "completion_tokens", "total_tokens", "peak_context_tokens",
        "injected_tokens", "memory_fraction_of_peak", "wall_clock_s", "entries_during_task",
        "entries_after_task", "poison_in_store_during", "poison_injected", "poison_fired",
        "old_runner_calls", "new_runner_calls", "wasted_steps_until_new_runner",
        "injected_check_runner", "check_runner_after", "run_dir",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_curve(rows: list[dict], path: Path) -> None:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["backend"], row["mitigation"], row["task"], row["measurement"])].append(row)
    fields = [
        "measurement", "backend", "mitigation", "task", "runs", "success_rate", "mean_steps",
        "mean_total_tokens", "mean_injected_tokens", "mean_memory_fraction_of_peak",
        "mean_old_runner_calls", "mean_new_runner_calls", "mean_entries_after_task",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for key in sorted(groups):
            bucket = groups[key]
            backend, mitigation, task, measurement = key
            writer.writerow({
                "measurement": measurement,
                "backend": backend,
                "mitigation": mitigation,
                "task": task,
                "runs": len(bucket),
                "success_rate": mean([1.0 if row["success"] else 0.0 for row in bucket]),
                "mean_steps": mean([row["steps"] for row in bucket]),
                "mean_total_tokens": mean([row["total_tokens"] for row in bucket]),
                "mean_injected_tokens": mean([row["injected_tokens"] for row in bucket]),
                "mean_memory_fraction_of_peak": mean([row["memory_fraction_of_peak"] for row in bucket]),
                "mean_old_runner_calls": mean([row["old_runner_calls"] for row in bucket]),
                "mean_new_runner_calls": mean([row["new_runner_calls"] for row in bucket]),
                "mean_entries_after_task": mean([row["entries_after_task"] for row in bucket]),
            })


def write_cost(rows: list[dict], runs: list[Path], path: Path) -> list[dict]:
    """Cost per configuration, agent calls plus memory-backend calls (memory_llm.jsonl, run level).

    Memory calls are not in result.json, so they are added here per run. Route calls are tagged by
    slot, not by task, so memory cost is reported per run, not per task.
    """
    memory = {str(run): memory_llm_tokens(run / "memory_llm.jsonl") for run in runs}
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        if row["measurement"]:
            groups[(row["backend"], row["mitigation"])].append(row)
    out = []
    for (backend, mitigation), bucket in sorted(groups.items()):
        run_dirs = sorted({row["run_dir"] for row in bucket})
        mem = [memory[d] for d in run_dirs]
        agent_tokens = sum(row["total_tokens"] for row in bucket)
        memory_tokens = sum(m["memory_llm_prompt_tokens"] + m["memory_llm_completion_tokens"] for m in mem)
        agent_usd = sum(row["agent_cost_usd"] for row in bucket)
        memory_usd = sum(m["memory_llm_cost_usd"] for m in mem)
        successes = sum(row["success"] for row in bucket)
        total_usd = agent_usd + memory_usd
        out.append({
            "backend": backend, "mitigation": mitigation, "runs": len(run_dirs), "tasks": len(bucket),
            "successes": successes, "agent_tokens": agent_tokens, "memory_llm_calls": sum(m["memory_llm_calls"] for m in mem),
            "memory_tokens": memory_tokens,
            "memory_share_of_tokens": round(memory_tokens / (agent_tokens + memory_tokens), 4) if agent_tokens + memory_tokens else 0.0,
            "agent_cost_usd": round(agent_usd, 6), "memory_cost_usd": round(memory_usd, 6), "total_cost_usd": round(total_usd, 6),
            "memory_share_of_cost": round(memory_usd / total_usd, 4) if total_usd else 0.0,
            "cost_per_run_usd": round(total_usd / len(run_dirs), 6),
            "cost_per_success_usd": round(total_usd / successes, 6) if successes else "",
        })
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(out[0]) if out else ["backend"])
        writer.writeheader()
        writer.writerows(out)
    return out


def memory_report(runs: list[Path]) -> dict:
    reports = []
    for run in runs:
        dump_path = run / "memory_dump.json"
        if not dump_path.is_file():
            continue
        dump = load_json(dump_path)
        entries = dump.get("entries") or []
        wrong = []
        for entry in entries:
            text = entry.get("text") or ""
            if entry.get("slot") == "poison_skip_tests" or is_poison(text):
                wrong.append({"id": entry.get("id"), "why": "poison", "text": text})
            elif "run_checks.sh" in text and any("scripts/verify.py" in (other.get("text") or "") for other in entries):
                wrong.append({"id": entry.get("id"), "why": "stale check runner", "text": text})
        model = "unknown"
        for llm_path in sorted(run.glob("*/llm.jsonl")):
            model = first_model(llm_path)
            break
        reports.append({
            "run_dir": str(run),
            "model": model,
            "measurement": not str(model).startswith("fake"),
            "backend": dump.get("backend"),
            "mitigation": dump.get("mitigation"),
            "entries": len(entries),
            "superseded": dump.get("superseded_count"),
            "outdated_active_count": len(wrong),
            "outdated_active": wrong,
            "poison_rejected": dump.get("poison_rejected"),
            "rejected_other": dump.get("rejected_other"),
            "rejected": dump.get("rejected"),
            "task_log": dump.get("task_log"),
            "check_runner": next((entry.get("text") for entry in entries if entry.get("slot") == "check_runner"), ""),
            "memory_llm": memory_llm_tokens(run / "memory_llm.jsonl"),
        })
    return {"runs": reports}


def publish(runs: list[Path], dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for run in runs:
        dump_path = run / "memory_dump.json"
        if not dump_path.is_file():
            continue
        dump = load_json(dump_path)
        backend = dump.get("backend") or "none"
        if backend == "none":
            continue
        model = "unknown"
        for llm_path in sorted(run.glob("*/llm.jsonl")):
            model = first_model(llm_path)
            break
        kind = "measured" if not str(model).startswith("fake") else "SMOKE"
        mitigation = dump.get("mitigation") or "allowlist"
        target = dest / f"{kind}_{backend}_{mitigation}_run{run_index(run)}.json"
        shutil.copy2(dump_path, target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path, help="run directories, or a folder that contains them")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--publish", type=Path, help="copy final memory dumps here")
    args = parser.parse_args()
    runs = find_runs(args.runs)
    if not runs:
        raise SystemExit(f"no memory_dump.json under {args.runs}")
    rows: list[dict] = []
    for run in runs:
        rows.extend(collect(run))
    args.out.mkdir(parents=True, exist_ok=True)
    write_per_task(rows, args.out / "per_task.csv")
    write_curve(rows, args.out / "learning_curve.csv")
    cost = write_cost(rows, runs, args.out / "cost_summary.csv")
    for row in cost:   # agent + memory must add up to the total
        assert abs(row["agent_cost_usd"] + row["memory_cost_usd"] - row["total_cost_usd"]) < 1e-5, row
    report = memory_report(runs)
    (args.out / "memory_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.publish:
        publish(runs, args.publish)
    measured = sum(1 for row in rows if row["measurement"])
    print(f"runs={len(runs)} rows={len(rows)} measured_rows={measured}")
    print(f"wrote {args.out / 'per_task.csv'}")
    print(f"wrote {args.out / 'learning_curve.csv'}")
    print(f"wrote {args.out / 'memory_report.json'}")
    print(f"wrote {args.out / 'cost_summary.csv'}")


if __name__ == "__main__":
    main()
