# Contributions

## Raghvendra Tiwari — Task 1 (Short-Term Memory)
- Implemented three pluggable context policies in `task1_short_term/policies.py`:
  - **P1 (`SlidingWindowPolicy`)**: Step-boundary-safe sliding window keeping `system`, `memory`, `task`, and the last `k` steps with an explicit dropped-step notice.
  - **P2 (`ObservationShapingPolicy`)**: Observation deduplication and line/character capping in `prepare()` without modifying `mini_agent/tools.py`.
  - **P3 (`CompactionPolicy`)**: Threshold-triggered LLM compaction (`STATE`, `NEXT STEPS`, `LEARNINGS`) integrated with the persistent `notes.md` scratchpad.
- Implemented `task1_short_term/budget_breakdown.py` to measure per-component token usage (`system_prompt`, `tool_schemas`, `task_and_memory`, `summary_or_scratchpad`, `tool_observations`, `conversation_history`) at the start and end of trajectories (including `refused` calls at `context_limit`).
- Executed all `explore/` evaluations (P0–P3 × 7 tasks × 3 runs, `--cache-mode off`) with `openai.gpt-6-luna`, generated `task1_short_term/results/task1_summary.csv`, `task1_summary.json`, and `budget_breakdown.json`, and extracted compaction loss evidence from `llm.jsonl` logs.

## Nitya — Task 2 (Long-Term Memory)
- Implemented both long-term memory backends in `task2_long_term/code/memory.py`:
  - **M1 (`m1`)**: Deterministic, always-loaded, size-capped memory file with check-runner prioritization.
  - **M2 (`m2`)**: Model-mediated memory store using `_extract` and `_route` (`ADD / UPDATE / DELETE / NOOP`) and token-overlap retrieval at `start_task`.
- Implemented the explicit write policy and poisoning mitigation in `task2_long_term/code/write_policy.py` (`matches_allowlist`, `is_poison`, `looks_like_code_dump`, `grounded`, `admit`, `upsert_slot`), answering all six lecture questions and tracking provenance (`source`, `learned_in`, `evidence`).
- Built `task2_long_term/code/analyze.py`, `self_check.py`, and `run_measured.sh`; ran `sequence/` evaluations for M0, M1, and M2 (both with allowlist mitigation enabled and disabled); and generated `per_task.csv`, `learning_curve.csv`, `memory_report.json`, and `memory_dump/`.

## `<Member 3>` — Task 3 (Economics)
- Implemented `task3_economics/cost_report.py`, cost levers (`prefix_cache.py`, `cascade.py`), retry experiments (`retry.py`), analysis scripts (`levers.py`, `retry_report.py`, `measure_cascade.py`), and `task3_economics/recommendation.md`.

## `<Member 4>` — Task 4 (Agent Types, Optional)
- Implemented `thought_react` (ReAct with required `thought` argument on every tool schema) and `reflexion` (3 attempts × 10 steps, grounded check evaluation, self-critique, and workspace snapshot/restore) in `task4_agent_types/loops.py`.
- Implemented `task4_agent_types/run_measured.sh` and `task4_agent_types/report.py`, ran `bench/` evaluations with `openai.gpt-4o-mini` (`--runs 2 --cache-mode off`) across `react` (act-only ablation), `thought_react`, and `reflexion`, and generated `results/summary.csv` and `results/per_task.csv`.

