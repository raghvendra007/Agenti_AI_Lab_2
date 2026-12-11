#!/usr/bin/env bash
# Task 4 measured runs: 3 loops x 10 bench tasks x 2 runs, gpt-4o-mini, fresh calls (~$0.40-0.50).
# Run from team-repo/. Calls go through the PaderPilot keys router (client given as $1, default ase_lab).
set -u
cd "$(dirname "$0")/.."
if [ -z "${UPB_AI_GATEWAY_KEY:-}" ]; then   # key not given by caller -> keys router
  export PADERPILOT_TOKEN_FILE="$HOME/.config/paderpilot/tokens/${1:-ase_lab}"
  source ../router_env.sh
fi
export UPB_AI_GATEWAY_BASE_URL="${UPB_AI_GATEWAY_BASE_URL:-https://ai-gateway.uni-paderborn.de/v1}"
P=../.venv/bin/python
M=openai.gpt-4o-mini
L=task4_agent_types/logs
mkdir -p "$L" task4_agent_types/results
run() {  # name, extra args...
  local n=$1; shift
  $P -m mini_agent.runner bench --model $M --runs 2 --cache-mode off \
     --extra-modules task4_agent_types/loops.py --run-dir "$L/$n" \
     --out task4_agent_types/results/bench_$n.json "$@" > "/dev/shm/t4_$n.log" 2>&1
  echo "$n rc=$? $(grep -c ' OK ' /dev/shm/t4_$n.log) OK"
}
run act_only      --loop react &
run thought_react --loop thought_react &
run reflexion     --loop reflexion --loop-options '{"attempts":3}' &
wait
