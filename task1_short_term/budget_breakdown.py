"""Task 1: Context budget breakdown from an agent run's llm.jsonl log.

Usage:
    python3 task1_short_term/budget_breakdown.py runs/<run_dir>/<task_id>/llm.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.llm_client import count_tokens


def breakdown_entry(entry: dict, notes_tokens: int = 0) -> dict:
    buckets = {
        "system_prompt": 0,
        "tool_schemas": entry.get("tools_tokens", 0),
        "task_and_memory": 0,
        "summary_or_scratchpad": 0,
        "tool_observations": 0,
        "conversation_history": 0,
    }
    for m in entry.get("message_tokens", []):
        kind = m.get("kind", "")
        toks = int(m.get("tokens", 0))
        if kind == "system":
            buckets["system_prompt"] += toks
        elif kind in ("task", "memory"):
            buckets["task_and_memory"] += toks
        elif kind == "summary":
            buckets["summary_or_scratchpad"] += toks
        elif kind == "observation":
            buckets["tool_observations"] += toks
        else:
            buckets["conversation_history"] += toks

    total = sum(buckets.values())
    return {
        "tag": entry.get("tag", "?"),
        "type": entry.get("type", "?"),
        "total_context_tokens": total,
        "notes_file_tokens": notes_tokens,
        "buckets": buckets,
    }


def analyze_log(jsonl_path: Path) -> list[dict]:
    notes_path = jsonl_path.parent / "notes.md"
    notes_tokens = count_tokens(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else 0

    calls: list[dict] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("type") in ("call", "refused") and str(entry.get("tag", "")).startswith("step"):
            calls.append(entry)

    if not calls:
        return []

    first = breakdown_entry(calls[0], notes_tokens=notes_tokens)
    last = breakdown_entry(calls[-1], notes_tokens=notes_tokens)
    return [first, last] if len(calls) > 1 else [first]


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 task1_short_term/budget_breakdown.py <path/to/llm.jsonl>")
        sys.exit(1)

    path = Path(sys.argv[1])
    results = analyze_log(path)
    print(f"=== Context Budget Breakdown: {path} ===")
    for item in results:
        total = max(1, item["total_context_tokens"])
        print(f"\n[{item['tag']} ({item['type']})] Total Context = {item['total_context_tokens']} tokens "
              f"(notes.md on disk = {item['notes_file_tokens']} tokens)")
        for name, toks in item["buckets"].items():
            pct = 100.0 * toks / total
            print(f"  {name:<24} {toks:>6} tokens ({pct:5.1f}%)")


if __name__ == "__main__":
    main()
