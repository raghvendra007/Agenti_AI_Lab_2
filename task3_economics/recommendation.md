# Task 3 – Recommendation

**Recommended: gpt-6-luna alone, one attempt, append-only context (full replay with the `prefix_stable` check),
no cascade, no retries.** Bench: 20/20 solved, $0.0015 model and $10.00 total cost per success (2 runs × 10
tasks). It saves **62% of the total cost per success** vs gpt-4o-mini alone ($26.37, 55% success) and **10%** vs
the cascade ($11.07, 95%). Vs the baseline it changes nothing measurable (−0.6% model cost, noise); it guards the
prompt cache, which is what keeps luna this cheap.

**Human review and rework dominate.** With 10 min review per submitted output, 10 min rework per failed task and
$60/h, model cost is ~0.02% of the total ($0.0015 of $10.00). One extra failure (+$10) costs as much as the model
calls of ~6,700 luna tasks. Success rate decides the total; token levers matter only at equal success.

| Configuration (bench) | Runs × tasks | Success | Model $/success | Total $/success |
|---|---|---|---|---|
| **luna, full replay (baseline)** | 2 × 10 | 20/20 | 0.00150 | 10.00 |
| luna, `prefix_stable` | 2 × 10 | 20/20 | 0.00149 | 10.00 |
| luna, `prefix_breaker` | 2 × 10 | 20/20 | 0.00445 (+197%) | 10.01 |
| gpt-4o-mini alone | 2 × 10 | 11/20 | 0.00766 | 26.37 |
| cascade gpt-4o-mini → luna | 2 × 10 | 19/20 | 0.01090 | 11.07 |
| mini, sequential retry ×3 (4 hard tasks) | 3 × 4 | 3/12 | 0.124 | 110.14 |
| mini, independent retry ×3 (4 hard tasks) | 3 × 4 | 5/12 | 0.042 | 64.05 |

- **Prefix caching:** the default order is already append-only (0 prefix breaks), so `prefix_stable` gains
  nothing; breaking the prefix drops the cache hit rate from 80% to 0% and triples model cost.
- **Cascade vs luna vs mini:** gpt-4o-mini costs *more* per task than luna and solves about half. The cascade
  recovers success (14 escalations: 11 needed, 3 unneeded, 1 failure missed) but pays for both models and takes
  65 s per task instead of 17 s.
- **Retry:** independent fresh attempts beat retries in one context (more successes, a third of the model cost).
  In one context, the context at attempt start grows from 1.1k → 7.4k → 13.3k tokens. Luna solved these 4 tasks
  8/8 in the baseline runs, so switching models beats either retry strategy.

## Limits

- **Few runs:** 2–3 runs per configuration, 10 tasks (retry: 4). 5 vs 3 of 12 or 19 vs 20 of 20 are noise; only
  large effects (cache 80% → 0%, mini 55% vs luna 100%) are solid.
- **Human costs are estimates** from `pricing.json`, not measured, yet they dominate every total.
- **Review assumption:** retry counts a review for every submitted attempt; the cascade and single-attempt runs
  one per final output. Reviewing only the last retry would lower the retry totals.
- **pricing.json is 1.1% above billed** for luna (bench; 1.6% on explore, 1 run): the first call of each
  conversation is billed at 80% of the input price. For gpt-4o-mini they matched. All costs above use pricing.json.
- **Latency under different load:** baseline run 1 ran alone, the other runs 2–5 processes in parallel; latency
  differences under ~10% are not meaningful.
- **The repro instruction changed gpt-4o-mini's prompt in the cascade:** it may have cost steps (11 of 14
  escalations were step-limit stops; stage-1 success 8/20 vs 11/20 for mini alone).
- **The retry oracle was the hidden check.** Production has none; an agent-visible signal misses wrong fixes on
  issue-only tasks, so real retries would do worse.
