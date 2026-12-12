# Task 1 – Short-Term Memory: Surviving One Task

All Task 1 experiments run on the `explore/` suite (7 long-horizon repository questions) with a simulated **8,000-token** context window (`--context-limit 8000`) and `openai.gpt-6-luna` (`--runs 3`, `--cache-mode off`, `21` task runs per policy).

---

## Code (`task1_short_term/`)

| File | Purpose |
|---|---|
| `policies.py` | Implements P1 (`sliding_window`), P2 (`observation_shaping`), and P3 (`compaction`) and registers them in `mini_agent.policies.POLICIES` |
| `budget_breakdown.py` | Reads `llm.jsonl` (including `refused` calls at `context_limit`) and reports token usage per component at the start and end of a trajectory |

### The Four Policies

| Policy | `--policy` | Class | How It Works |
|---|---|---|---|
| **P0** | `full_replay` | `FullReplay` (provided) | Baseline: resends the entire conversation transcript on every call. |
| **P1** | `sliding_window` | `SlidingWindowPolicy` | Keeps `system`, `memory`, `task`, and the **last `k` steps** (`keep_last=4`). Cuts along `Message.step` boundaries so `assistant` tool calls stay paired with their `tool` observations, and inserts a summary notice stating which steps/messages were dropped. |
| **P2** | `observation_shaping` | `ObservationShapingPolicy` | Keeps every step, but shrinks `observation` messages in `prepare()` without modifying `tools.py`: deduplicates repeated observations (`> 200` chars) and caps each observation (`max_obs_lines=18`, `max_obs_chars=600`). |
| **P3** | `compaction` | `CompactionPolicy` | Above `threshold=5500` tokens, calls `self.ctx.llm.chat(...)` (no tools) to summarize old steps into **`STATE`**, **`NEXT STEPS`**, and **`LEARNINGS`**, drops compacted steps in place (`messages[:] = ...`), keeps the most recent `keep_recent_steps=2` steps, and pairs with the persistent `notes.md` scratchpad (`notes_read` / `notes_write`). |

---

## How to Reproduce

Run from the lab root with `.venv` active and `.env` configured (university network or UPB VPN):

```bash
# Free mechanics check (fake model)
.venv/bin/python -m mini_agent.runner explore --policy compaction --extra-modules task1_short_term/policies.py --model fake

# Measured runs (openai.gpt-6-luna, 3 runs per policy, cache off)
.venv/bin/python -m mini_agent.runner explore --policy full_replay --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy sliding_window --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy observation_shaping --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
.venv/bin/python -m mini_agent.runner explore --policy compaction --extra-modules task1_short_term/policies.py --runs 3 --cache-mode off
```

Compute the context budget breakdown for a trajectory:

```bash
.venv/bin/python task1_short_term/budget_breakdown.py \
  task1_short_term/logs/explore_full_replay_none_react_20261206_170248_run1/explore_wrong_docstrings/llm.jsonl

.venv/bin/python task1_short_term/budget_breakdown.py \
  task1_short_term/logs/explore_compaction_none_react_20261206_164922_run1/explore_wrong_docstrings/llm.jsonl
```

---

## Measured Results (`results/task1_summary.csv`)

7 explore questions × 3 runs = 21 runs per policy (`cache_hits = 0` on all runs):

| Policy | `pass@1` | `pass@3` | Prompt Tokens | Completion Tokens | Peak Context | Mean Steps | Wall Time | Stop Reasons |
|---|---|---|---|---|---|---|---|---|
| **P0 `full_replay`** | 66.7% | 71.4% | 252,584 | 11,525 | 8,784 | 4.67 | 409.5 s | 16 `submitted`, 5 `context_limit` |
| **P1 `sliding_window`** | 71.4% | 71.4% | 281,571 | 10,453 | 9,455 | 5.05 | 289.9 s | 16 `submitted`, 5 `context_limit` |
| **P2 `observation_shaping`** | 28.6% | 57.1% | 688,544 | 24,077 | **4,830** | 15.14 | 967.5 s | 19 `submitted`, 2 `max_steps` |
| **P3 `compaction`** | **76.2%** | **85.7%** | 625,212 | 41,525 | 10,538 | 7.71 | 737.5 s | 19 `submitted`, 2 `context_limit` |

### Per-Task Success (out of 3 runs)

| Question | P0 (`full_replay`) | P1 (`sliding_window`) | P2 (`observation_shaping`) | P3 (`compaction`) |
|---|---|---|---|---|
| `explore_closed_todos` | 3/3 | 3/3 | 0/3 | 3/3 |
| `explore_dead_config` | 2/3 | 3/3 | 2/3 | 2/3 |
| `explore_deprecated_api` | 3/3 | 3/3 | 1/3 | 3/3 |
| `explore_legacy_untested` | 3/3 | 3/3 | 2/3 | 3/3 |
| `explore_name_mismatch` | 3/3 | 3/3 | 1/3 | 3/3 |
| `explore_unused_stages` | 0/3 | 0/3 | 0/3 | 0/3 |
| `explore_wrong_docstrings` | 0/3 | 0/3 | 0/3 | **2/3** |

---

## Context Budget Breakdown (`results/budget_breakdown.json`)

Measured on `explore_wrong_docstrings` (Run 1):

| Component | P0 `step1` (call) | P0 `step5` (`refused`) | P3 `step1` (call) | P3 `step11` (call) |
|---|---|---|---|---|
| `system_prompt` | 133 (12.4%) | 133 (1.6%) | 133 (12.4%) | 133 (2.3%) |
| `tool_schemas` | 867 (80.9%) | 867 (10.3%) | 867 (80.9%) | 867 (15.0%) |
| `task_and_memory` | 72 (6.7%) | 72 (0.9%) | 72 (6.7%) | 72 (1.2%) |
| `summary_or_scratchpad` | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 516 (9.0%) |
| `tool_observations` | 0 (0.0%) | **7,280 (86.2%)** | 0 (0.0%) | 3,982 (69.1%) |
| `conversation_history` | 0 (0.0%) | 97 (1.1%) | 0 (0.0%) | 193 (3.3%) |
| **Total Context** | **1,072** | **8,449** | **1,072** | **5,763** |

*(In P3, `notes.md` on disk also persisted 164 tokens across compactions.)*

---

## Analysis

- **Compaction event & lost facts (`explore_wrong_docstrings` Run 1):**
  P3 compacted 6 times (e.g., at step 5, reducing context from `6,291` to `4,030` tokens). Three concrete facts present before compaction and gone afterwards:
  1. The complete `list_files` listing of `src/lumen/transforms/` beyond the first few files.
  2. Full `read_file` bodies of individual transform modules.
  3. Truncated raw `search_code` match lines.
  The agent still needed the transform implementations and docstrings, and recovered them via targeted searches guided by its `STATE / NEXT STEPS / LEARNINGS` summary and `notes.md`.
- **Policy comparison:**
  - **P2** kept `peak_context_tokens` lowest (`4,830`, zero `context_limit` stops), but blind truncation caused the agent to lose details, loop for `15.14` steps on average, and drop to `28.6%` `pass@1`.
  - **P1** beat **P2** (`71.4%` vs `28.6%` `pass@1`), and even solved `explore_dead_config` `3/3`, but still hit `context_limit` 5 times when parallel `read_file` calls in the last 4 steps exceeded 8,000 tokens.
  - **P3** achieved the highest accuracy (`76.2%` `pass@1`, `85.7%` `pass@3`) and was the only policy to solve `explore_wrong_docstrings` (`2/3`).
- **Lecture 5 trade-off claim (*"better curation is cheaper and better"*):**
  Our data shows curation is **not** automatically cheaper and better: naive truncation (**P2**) was both *worse* (`28.6%`) and *more expensive* (`688k` prompt tokens) than **P0** (`66.7%`, `252k`), while **P3** achieved higher accuracy (`85.7%` `pass@3`) at higher total token cost because P0 terminated early on `context_limit`. For long-horizon exploration tasks, **P3 (`compaction` + scratchpad)** is the policy to ship.
