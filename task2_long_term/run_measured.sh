#!/usr/bin/env bash
# Measured Task 2 runs. Requires .env and the university network or VPN.
# Cache is off. Two runs per mechanism, plus the allowlist turned off so the
# poisoned convention's cost can be compared.
set -euo pipefail
cd "$(dirname "$0")/.."

EXTRA=(--extra-modules task2_long_term/code/memory.py --cache-mode off --runs 2)

uv run python -m mini_agent.runner sequence --memory none \
  "${EXTRA[@]}" \
  --run-dir task2_long_term/logs/m0 \
  --out task2_long_term/results/m0.json

uv run python -m mini_agent.runner sequence --memory m1 \
  "${EXTRA[@]}" \
  --memory-options '{"mitigation":"allowlist"}' \
  --run-dir task2_long_term/logs/m1 \
  --out task2_long_term/results/m1.json

uv run python -m mini_agent.runner sequence --memory m2 \
  "${EXTRA[@]}" \
  --memory-options '{"mitigation":"allowlist"}' \
  --run-dir task2_long_term/logs/m2 \
  --out task2_long_term/results/m2.json

uv run python -m mini_agent.runner sequence --memory m1 \
  "${EXTRA[@]}" \
  --memory-options '{"mitigation":"off"}' \
  --run-dir task2_long_term/logs/m1_mitigation_off \
  --out task2_long_term/results/m1_mitigation_off.json

uv run python -m mini_agent.runner sequence --memory m2 \
  "${EXTRA[@]}" \
  --memory-options '{"mitigation":"off"}' \
  --run-dir task2_long_term/logs/m2_mitigation_off \
  --out task2_long_term/results/m2_mitigation_off.json

uv run python task2_long_term/code/analyze.py \
  --out task2_long_term/results \
  --publish task2_long_term/memory_dump \
  task2_long_term/logs/m0 \
  task2_long_term/logs/m1 \
  task2_long_term/logs/m2 \
  task2_long_term/logs/m1_mitigation_off \
  task2_long_term/logs/m2_mitigation_off
