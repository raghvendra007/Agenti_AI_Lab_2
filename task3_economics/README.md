# Task 3 – Economics: where every number comes from

Everything here is computed from the logs in `logs/`. Run all commands from the lab folder. We ran them with
`.venv/bin/python` (the environment `uv sync` creates; `uv run python` is the same). All runs used
**`--cache-mode off`**: no call was answered from `.llm_cache/`, and the `cache_salt` (config id + run index) made
every run a real new run at the gateway too. Budgets were the defaults: `--max-steps 30`,
`--max-prompt-tokens 400000`, no context limit on bench, 8000 tokens on explore. The exact configuration of every
run is also in the `config` block of its runner results file in `results/`.

## Code

| File | What it is |
|---|---|
| `cost_report.py` | tokens and cost per component, cache hits/misses, cost per completed/successful task, T1–T4, `--timeline` |
| `prefix_cache.py` | policies `prefix_stable` (cache-friendly, checks for prefix breaks) and `prefix_breaker` (cache-unfriendly) |
| `cascade.py` | loop `cascade`: gpt-4o-mini, escalate to gpt-6-luna on an agent-visible failure signal |
| `measure_cascade.py` | runs the hidden check on the kept stage-1 workspaces afterwards (measuring only) |
| `retry.py` | loops `retry_sequential` and `retry_independent`, hidden check as oracle |
| `levers.py`, `retry_report.py` | build `results/levers.csv` and `results/retry.csv` from the logs |

## Runs: command, log folder, model, number of runs

| Log folder | Command (`.venv/bin/python -m mini_agent.runner ...`) | Model | Runs × tasks |
|---|---|---|---|
| `logs/bench_luna_baseline/` (stamp `120842`) | `bench --model openai.gpt-6-luna --cache-mode off` | gpt-6-luna | 1 × 10 |
| `logs/bench_luna_baseline_run2/` (`134324`) | `bench --model openai.gpt-6-luna --cache-mode off` | gpt-6-luna | 1 × 10 |
| `logs/explore_p0/` (`132634`) | `explore --policy full_replay --model openai.gpt-6-luna --cache-mode off` | gpt-6-luna | 1 × 7 |
| `logs/bench_prefix_stable/` (`134324`) | `bench --policy prefix_stable --extra-modules task3_economics/prefix_cache.py --model openai.gpt-6-luna --cache-mode off --runs 2` | gpt-6-luna | 2 × 10 |
| `logs/bench_prefix_breaker/` (`134324`) | `bench --policy prefix_breaker --extra-modules task3_economics/prefix_cache.py --model openai.gpt-6-luna --cache-mode off --runs 2` | gpt-6-luna | 2 × 10 |
| `logs/bench_mini_alone/` (`135816`) | `bench --model openai.gpt-4o-mini --cache-mode off --runs 2` | gpt-4o-mini | 2 × 10 |
| `logs/bench_cascade/` (`135816`) | `bench --loop cascade --extra-modules task3_economics/cascade.py --model openai.gpt-4o-mini --cache-mode off --runs 2` | gpt-4o-mini → gpt-6-luna | 2 × 10 |
| `logs/retry_sequential/` (`143158`) | `bench --loop retry_sequential --extra-modules task3_economics/retry.py --model openai.gpt-4o-mini --cache-mode off --tasks bench03_negative_amounts,bench04_thousands_sep,bench05_shared_errors,bench08_default_stages --runs 3` | gpt-4o-mini | 3 × 4 |
| `logs/retry_independent/` (`143158`) | same with `--loop retry_independent` | gpt-4o-mini | 3 × 4 |

- Runs with the same stamp ran in parallel on one key (`134324`: 3 processes; `135816`: 2; `143158`: 2). Baseline
  run 1 and explore ran alone. This matters for latency (see `recommendation.md`).
- The cascade's models are the loop defaults (`cheap` = `openai.gpt-4o-mini`, `strong` = `openai.gpt-6-luna`);
  `--model` only sets the client's default and the label.
- After each run the run directory was copied out of `runs/` without `workspace_*` folders and `memory/`
  (`rsync -a --exclude='workspace*' --exclude='memory/' runs/<run>/ task3_economics/logs/<folder>/[<run>/]`), and
  the runner's results file was copied to `results/` unchanged. The gpt-4o-mini-alone run folders and results file
  were renamed on copying, from `bench_full_replay_none_react_20261210_135816*` to `bench_mini_alone_20261210_135816*`.
- Cascade only: before copying, `measure_cascade.py runs/bench_full_replay_none_cascade_20261210_135816_run1
  runs/..._run2 --csv task3_economics/results/cascade_escalations.csv` ran the hidden check on the kept stage-1
  workspaces and wrote `stage1_check.json` into each task folder; that file is in the logs.

## Reports: regenerate from the logs

These are the files `results/` holds besides the runner results files (`<suite>_<policy>_<memory>_<loop>_<stamp>.json`
and `bench_mini_alone_<stamp>.json`, which are copied runner output, not computed from the logs). Set
`L=task3_economics/logs R=task3_economics/results` first.

```bash
.venv/bin/python task3_economics/cost_report.py $L/bench_luna_baseline --json $R/bench_luna_baseline_cost_report.json > $R/bench_luna_baseline_cost_report.txt
.venv/bin/python task3_economics/cost_report.py $L/explore_p0 --json $R/explore_p0_cost_report.json > $R/explore_p0_cost_report.txt
.venv/bin/python task3_economics/cost_report.py $L/explore_p0 --timeline --csv $R/explore_p0_timeline.csv --plot $R/explore_p0_timeline.png --title "Tokens per model call: explore_unused_stages (P0 full replay, gpt-6-luna)" > /dev/null
.venv/bin/python task3_economics/levers.py --out $R/levers.csv baseline=$L/bench_luna_baseline,$L/bench_luna_baseline_run2 prefix_stable=$L/bench_prefix_stable prefix_breaker=$L/bench_prefix_breaker mini_alone=$L/bench_mini_alone cascade=$L/bench_cascade > /dev/null
.venv/bin/python task3_economics/measure_cascade.py $L/bench_cascade/bench_full_replay_none_cascade_20261210_135816_run1 $L/bench_cascade/bench_full_replay_none_cascade_20261210_135816_run2 --csv $R/cascade_escalations.csv
.venv/bin/python task3_economics/retry_report.py sequential=$L/retry_sequential independent=$L/retry_independent --out $R/retry.csv --attempts-out $R/retry_attempts.csv > /dev/null
```

| Report | Based on | Numbers in it |
|---|---|---|
| `bench_luna_baseline_cost_report.{json,txt}` | `bench_luna_baseline` (1 × 10, luna) | components, cache, T1–T4, per task |
| `explore_p0_cost_report.{json,txt}` | `explore_p0` (1 × 7, luna) | same, explore |
| `explore_p0_timeline.{csv,png}` | `explore_p0/explore_unused_stages` (longest trajectory) | tokens per step and component |
| `levers.csv` | baseline (2 × 10), prefix_stable, prefix_breaker, mini_alone, cascade (2 × 10 each) | success, cache hit rate, cost per success, latency, escalations |
| `cascade_escalations.csv` | `bench_cascade` (2 × 10) + `stage1_check.json` | escalation, signals, needed/unneeded/missed per task run |
| `retry.csv`, `retry_attempts.csv` | `retry_sequential`, `retry_independent` (3 × 4 each) | pass@k, success attempt, tokens, costs, context growth |
| `../recommendation.md` | `levers.csv`, `retry.csv`, `cascade_escalations.csv`, both cost reports | every figure there is copied from these files |

Needed/unneeded/missed in `cascade_escalations.csv` (and `escalations_needed`/`_unneeded`/`missed_failures` in
`levers.csv`) come from `stage1_check.json`: the hidden-check result on gpt-4o-mini's stage-1 workspace, recorded
by `measure_cascade.py` right after the cascade runs and never seen by the cascade.
`measure_cascade.py` on the copied logs (no workspaces) reuses the stored `stage1_check.json`; on `runs/` with the
workspaces it would run the hidden check again.

## Costs and definitions

- **Primary cost: `pricing.json`** (tokens from the log × the shared prices). The gateway's billed
  `usage.cost_usd` is reported next to it as a check. For gpt-6-luna, pricing.json is **1.1% above billed** on bench
  (1.6% on explore): the gateway bills the **first call of every conversation at 80% of the input price**
  (exactly 0.8000 × `prompt_tokens` on all 10 first calls of the bench baseline); all other calls match pricing.json to within
  $0.0000001. For gpt-4o-mini the two matched exactly on the single-attempt runs.
- **Attempt:** one run of the agent loop; it starts at a log entry tagged `step1`.
- **Completed:** every attempt that ran, whatever its stop reason (`context_limit` stops included).
- **Successful:** the task's result passed the suite's check (hidden test + project tests).
- **Review / rework:** one review (10 min) per submitted final output (per task; for the cascade only its final
  output); a `context_limit`/`max_steps` stop has nothing to review. Retry measurement: one review per *submitted
  attempt*. Rework (10 min) for every task that did not pass, `context_limit` stops included. $60/h.
- **T1 model calls** (measured: logged tokens × pricing.json, memory-backend calls included). **T2 tools and
  infrastructure** (estimated: measured wall clock × `compute_per_hour`; upper bound, includes model latency).
  **T3 retries/failures** (measured: T1+T2 of attempts that did not produce a success; shown, not added), with the
  retry amplification factor 1/p = completed attempts per success and its extra cost (1/p − 1) × T1+T2 per attempt.
  **T4 human verification and rework** (estimated: the review/rework rule above). Total = T1 + T2 + T4.
