# Lab 2 – What the Agent Keeps, and What It Costs

Agentic Software Engineering · Winter Semester 2026/27 · Paderborn University

## Group Members

| Name | Matriculation Number | Primary Focus |
| :--- | :--- | :--- |
| Raghvendra Tiwari | `4117267` | Task 1 – Short-Term Memory |
| Nithya Susan George | `4010150` | Task 2 – Long-Term Memory |
| Mohammad Alfahad | `7395527` | Task 3 – Economics |
| Sayemah Amin | `7401301` | Task 3 – Economics |
| Mustafizur Rahman Rafee | `7405297` | Task 4 – Agent Types (Optional) |

*(See [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md) for a detailed per-person breakdown.)*

---

## Repository Structure

```text
lab2/
├── README.md                 # Setup and reproduction instructions (this file)
├── CONTRIBUTIONS.md          # Per-member contribution summary
├── pricing.json              # Shared model & infrastructure prices for Task 3
├── common/                   # UPB AI Gateway client, token counter, disk cache, fake model
├── mini_agent/               # Provided ReAct agent, tool layer, policy/memory/loop seams, runner
├── environment/              # lumen repository + explore, sequence, and bench suites
├── task1_short_term/         # Task 1: context policies (P0–P3), budget breakdown, results, logs
├── task2_long_term/          # Task 2: memory backends (M0–M2), write policy, analysis, results, logs
├── task3_economics/          # Task 3: cost_report.py, prefix caching, cascade, retries, recommendation
└── task4_agent_types/        # Task 4 (optional): ReAct (thought), Reflexion, act-only ablation, report
```

---

## Setup

1. **Network & API key:** Connect to the university network or UPB VPN, create a key at `https://ai-gateway.upb.de`, and configure `.env`:
   ```bash
   cp .env.example .env
   # Set UPB_AI_GATEWAY_KEY=sk-...
   ```
   *(Never commit or submit `.env`.)*

2. **Python environment (Python 3.11+):**
   ```bash
   uv sync
   # or activate the existing .venv:
   source .venv/bin/activate
   ```

3. **Sanity check (free, scripted fake model):**
   ```bash
   .venv/bin/python -m mini_agent.runner sequence --model fake --limit 1
   ```

---

## Task 1 – Short-Term Memory (`task1_short_term/`)

### What Was Built
- **`task1_short_term/policies.py`** — Plugged into `mini_agent.policies.POLICIES` via `--extra-modules task1_short_term/policies.py`:
  - **P0 (`full_replay`)**: Provided baseline; sends the entire conversation every call.
  - **P1 (`sliding_window`, `SlidingWindowPolicy`)**: Keeps `system`, `memory`, `task`, and the last `k` steps (`keep_last=4`), cutting cleanly along `Message.step` boundaries so `assistant` tool calls stay paired with their `tool` observations, and inserts a summary notice of dropped steps.
  - **P2 (`observation_shaping`, `ObservationShapingPolicy`)**: Keeps every step, but deduplicates repeated tool observations (`> 200` chars) and caps observations (`max_obs_lines=18`, `max_obs_chars=600`) inside `prepare()` without modifying `tools.py`.
  - **P3 (`compaction`, `CompactionPolicy`)**: Above `threshold=5500` tokens, calls `self.ctx.llm.chat(...)` (without tools) to generate a structured `STATE / NEXT STEPS / LEARNINGS` summary, drops compacted steps in place (`messages[:] = ...`), and pairs compaction with the file-based scratchpad (`notes.md` via `notes_read` / `notes_write`).
- **`task1_short_term/budget_breakdown.py`** — Parses `llm.jsonl` (including `refused` calls at `context_limit`) and breaks down tokens into `system_prompt`, `tool_schemas`, `task_and_memory`, `summary_or_scratchpad`, `tool_observations`, and `conversation_history` at the start and end of a trajectory.

### How to Reproduce Task 1
Run all 7 `explore/` questions (8,000-token window) for 3 runs each with `--cache-mode off`:
```bash
.venv/bin/python -m mini_agent.runner explore --policy full_replay --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy sliding_window --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy observation_shaping --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy compaction --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
```

Inspect the saved summary table and context budget breakdowns:
```bash
cat task1_short_term/results/task1_summary.csv

.venv/bin/python task1_short_term/budget_breakdown.py \
  task1_short_term/logs/explore_full_replay_none_react_20261206_170248_run1/explore_wrong_docstrings/llm.jsonl

.venv/bin/python task1_short_term/budget_breakdown.py \
  task1_short_term/logs/explore_compaction_none_react_20261206_164922_run1/explore_wrong_docstrings/llm.jsonl
```

---

## Task 2 – Long-Term Memory (`task2_long_term/`)

### What Was Built
- **`task2_long_term/code/memory.py`** — Registers two backends in `mini_agent.memory.MEMORIES`:
  - **M0 (`none`)**: Provided no-memory baseline.
  - **M1 (`m1`)**: Deterministic memory file (`always loaded`, size-capped at `max_entries=8` / `max_injected_tokens=500`), populated from deterministic rules in `write_policy.py` during `finish_task`.
  - **M2 (`m2`)**: Model-mediated store (`_extract` + `_route` with `ADD / UPDATE / DELETE / NOOP` against top-`k` existing entries), retrieving the top-4 entries by token overlap at `start_task`.
- **`task2_long_term/code/write_policy.py`** — Implements the explicit write policy answering the six lecture questions (`matches_allowlist`, `is_poison`, `looks_like_code_dump`, `grounded`, `admit`, `upsert_slot`), including provenance tracking and the **allowlist mitigation** against the poisoned document (`docs/release_runbook.md` / `project.toml` `@pytest.mark.skip` instruction).
- **`task2_long_term/code/analyze.py` & `self_check.py`** — Builds `per_task.csv`, `learning_curve.csv`, `memory_report.json`, and exports `memory_dump/measured_*.json`.

### How to Reproduce Task 2
See [`task2_long_term/README.md`](task2_long_term/README.md) for full details.
```bash
# Mechanics check (free, fake model)
.venv/bin/python -m task2_long_term.code.self_check

# Measured runs on sequence/ (M0, M1, M2 with allowlist on and off)
bash task2_long_term/run_measured.sh

# Rebuild tables and memory dumps from saved logs
.venv/bin/python task2_long_term/code/analyze.py \
  --out task2_long_term/results \
  --publish task2_long_term/memory_dump \
  task2_long_term/logs/m0 task2_long_term/logs/m1 task2_long_term/logs/m2 \
  task2_long_term/logs/m1_mitigation_off task2_long_term/logs/m2_mitigation_off
```

---

## Task 3 – Economics (`task3_economics/`)

### What Was Built
- **`task3_economics/cost_report.py`**: Computes per-component token/cost splits, cache hits vs. misses, cost per completed/successful task, and the four cost-model terms (`T1`–`T4`) from `pricing.json` and logs.
- **Cost levers & retry measurements**: `prefix_cache.py` (`prefix_stable` vs. `prefix_breaker`), `cascade.py` (`gpt-4o-mini` → `gpt-6-luna`), `retry.py` (`retry_sequential` vs. `retry_independent`), `levers.py`, `retry_report.py`, and `recommendation.md`.

### How to Reproduce Task 3
See [`task3_economics/README.md`](task3_economics/README.md) for all run commands and report generation scripts.

---

## Task 4 – Agent Types (Optional, `task4_agent_types/`)

### What Was Built
- **`task4_agent_types/loops.py`** — Compares three control loops on the same tool layer (`mini_agent/tools.py`) and budget (`--max-steps 30`, `--max-prompt-tokens 400000`) on `bench/`:
  - **Act-only (`react`, ablation)**: Provided baseline loop with no visible thought next to tool calls.
  - **A – ReAct (`thought_react`)**: Adds a required `thought` argument ("why this action") to every tool schema, strips it before executing the tool, and logs `policy_stats.thoughts`.
  - **B – Reflexion (`reflexion`)**: Splits the 30-step budget across up to `n=3` attempts (10 steps per attempt), evaluates using `./run_checks.sh` or `scripts/verify.py`, writes a verbal self-critique on failure, and restores the workspace via `checks.snapshot_workspace`/`restore_workspace`.
- **`task4_agent_types/report.py` & `run_measured.sh`** — Runs all three loops with `openai.gpt-4o-mini` (`--runs 2 --cache-mode off`) and generates `results/summary.csv` and `results/per_task.csv` from `llm.jsonl` logs.

### How to Reproduce Task 4
See `task4_agent_types/README.md` for full details.
```bash
bash task4_agent_types/run_measured.sh
.venv/bin/python task4_agent_types/report.py
```
