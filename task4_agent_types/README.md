# Task 4 – Agent types: same task, different loops

Three control loops on the same tool layer (`mini_agent/tools.py`, unchanged), same bench suite,
same budget per task (`--max-steps 30`, `--max-prompt-tokens 400000`, the runner defaults).

| Loop | `--loop` | What it is |
|---|---|---|
| Act-only (ablation) | `react` (provided) | The provided loop. The model writes no text next to its tool calls, so there is no visible thought. |
| A – ReAct | `thought_react` | Every tool schema gets a required `thought` argument ("why this action"). The loop strips it before the tool runs and counts it (`policy_stats.thoughts`). |
| B – Reflexion | `reflexion` | Up to 3 attempts, the 30 steps are **split** (10 per attempt). After each attempt the loop runs the project's own checks (`./run_checks.sh`, or `scripts/verify.py`). If they fail, the model writes a critique that is added to the next attempt's prompt, and the workspace is restored with `checks.snapshot_workspace`/`restore_workspace`. The hidden tests are never used by the loop. |

Code: `loops.py` (A and B). Runs: `run_measured.sh`. Table: `report.py`.

## Runs

All with `openai.gpt-4o-mini`, `--runs 2`, `--cache-mode off`, 10 bench tasks: 20 task runs per loop.
`cache_hits` = 0 in every results file.

```bash
task4_agent_types/run_measured.sh          # the 3 loops, logs in logs/<loop>/, results in results/bench_<loop>.json
python task4_agent_types/report.py         # results/summary.csv and results/per_task.csv from the logs
```

`report.py` reads `llm.jsonl`, not `result.json`: Reflexion's critique calls are in `llm.jsonl` but not in
`result.json`'s tokens, and `result.json`'s `wall_clock_s` covers only Reflexion's last attempt.
Wall-clock below = first to last model call of a task. Cost = `usage.cost_usd` as billed by the gateway.

## Results (2 runs × 10 tasks per loop)

| Loop | Solved (run 1 / run 2) | Mean steps | Prompt tokens | Output tokens | Mean wall-clock | Cost | $ per task | **$ per success** |
|---|---|---|---|---|---|---|---|---|
| Act-only | 10/20 (5 / 5) | 12.1 | 1.08M | 12.4k | 25 s | $0.099 | 0.0050 | **0.0099** |
| A – ReAct (thought) | 13/20 (6 / 7) | 12.1 | 1.43M | 26.3k | 40 s | $0.135 | 0.0067 | **0.0104** |
| B – Reflexion (n=3) | 9/20 (4 / 5) | 13.1 | 0.66M | 17.5k | 26 s | $0.072 | 0.0036 | **0.0080** |

Per task (Y = solved, one letter per run):

| Task | Feedback (`tasks.json`) | Act-only | ReAct | Reflexion |
|---|---|---|---|---|
| bench01_to_str_none | failing-test | YY | YY | YY |
| bench02_validation_index | failing-test | YY | .Y | .Y |
| bench03_negative_amounts | issue-only | .. | .. | .. |
| bench04_thousands_sep | issue-only | .. | .. | .. |
| bench05_shared_errors | issue-only | .. | Y. | .. |
| bench06_csv_delimiter | issue-only | YY | YY | YY |
| bench07_parse_loose | issue-only | YY | YY | YY |
| bench08_default_stages | issue-only | .. | YY | .. |
| bench09_project_root | misleading | YY | YY | YY |
| bench10_deprecated_decorator | misleading | .. | .Y | .. |

## What the numbers say (and don't)

- **ReAct vs act-only: 13 vs 10 of 20.** The gain is on bench05, bench08 and bench10 (4 task runs), and it loses
  one on bench02. With 2 runs per loop this is **not bigger than the noise**: the two runs of one loop already
  differ by up to 1 task, and a 3-task difference on 20 is not significant (Fisher's exact test, p ≈ 0.5).
  What is clear: the thought **doubles output tokens** (12k → 26k), adds 33% prompt tokens (the thoughts stay in
  the history) and 60% wall-clock. Cost per success is about the same ($0.0104 vs $0.0099).
- **Thought was always filled:** 254 thoughts for 254 tool calls.
- **Reflexion solved 9/20, and only 1 task run on attempt 2** (bench01, run 1). Attempt 1 there used all 10 of
  its steps, so this success **cannot be called self-correction**: an act-only attempt with more steps solves
  bench01 in both runs. 3 more retries ended with the visible checks passing but the hidden test failing
  (bench02 run 1, bench04 run 1, bench05 run 2): the grounded evaluator said "done" and was wrong.
- **Where Reflexion broke:** it stops as soon as the project's checks pass. On bug-report-only tasks those checks
  pass before and after the fix, so attempt 1 "passed" even when it ran out of its 10 steps with nothing fixed
  (bench03, bench08: `stop=max_steps`, `visible_checks_ok=true`). Then Reflexion is just act-only with a third of
  the budget. This is why it is the cheapest per task and per success, and it solves the fewest.
- **When Reflexion retried:** on the 2 failing-test tasks (bench01, bench02), on bench10 (misleading: something
  fails away from the bug, so all 3 attempts failed in both runs), and on 2 issue-only task runs where the agent's
  own edit broke a project test (bench04 run 1, bench05 run 2). On the other issue-only task runs it never retried.
- The loop also writes a critique after the last failed attempt (bench10, 2 wasted calls).

## The two axes

| Loop | Eager ↔ deliberate | Commit ↔ self-correcting | Why |
|---|---|---|---|
| Act-only | eager | commit | acts at once, no visible plan, never checks its own result |
| A – ReAct | a little more deliberate | commit | writes a reason before each action, but one pass, never goes back |
| B – Reflexion | eager inside an attempt | self-correcting (in theory) | each attempt is act-only; between attempts a test decides and a critique is kept. In our runs the test signal was too weak to trigger it |

## Which loop for which task

- **Good test signal** (a failing test or a reproduction script exists): Reflexion can use it. Retries are only
  worth it if each attempt still has enough steps; with 10 of 30 they are too short for the harder tasks.
- **Weak test suite / bug report only:** not Reflexion. Its evaluator passes before the fix, so it stops early
  with a third of the budget, or accepts a wrong fix. Use one long attempt (act-only or ReAct), or let the agent
  write a reproduction test first and use that as the evaluator.
- **Misleading signal** (bench09, bench10): retrying on a test that fails for another reason burns attempts
  (bench10: 3 × 10 steps, 0/2). Here the extra deliberation of ReAct got the only bench10 success.
- **ReAct vs act-only:** the visible thought costs 2× output tokens for a gain we cannot separate from noise.
  Lecture claim (reasoning before acting helps): our data points that way but does not show it.

## Act-only ablation: what it removes and what it can't

It removes the **visible** reasoning (the `thought` text in the history the model sees again). It cannot remove
the model's **hidden** reasoning: the gateway ignores `reasoning_effort`. gpt-4o-mini is not a reasoning model, so
for it the ablation is close to "no reasoning text at all"; for gpt-6-luna it would not be.

## Limits

2 runs per loop, 10 tasks, one model. Changing the attempt count or the step split would change B's numbers.
Reflexion's stopping rule (stop when the project's checks pass) is the design choice that decides its result.
