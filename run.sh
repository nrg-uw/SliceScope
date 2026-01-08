#!/bin/bash

WORKLOAD="DEMO"
DIR="data"

mkdir -p "$DIR"

# python3 -m "simulator.schemes.intpath" --experiment_dir "$DIR" --workload "$WORKLOAD"

# # python3 -m "simulator.schemes.deltaint" \
# #   --experiment_dir "${DIR}" \
# #   --workload "${WORKLOAD}" \
# #   --deltas "{'eMBB': 5e-6, 'URLLC': 5e-6, 'mMTC': 5e-5}"
# #   # --deltas "{'eMBB': 6e-6, 'URLLC': 4e-6, 'mMTC': 1e-5}"
  

python3 -m "simulator.schemes.slicescope" \
  --experiment_dir "${DIR}" \
  --workload "${WORKLOAD}" \
  --deltas "{'eMBB': 6e-6, 'URLLC': 4e-6, 'mMTC': 1e-5}" \
  --initial_timeout 1 \
  --optimizer_timeout 1 \
  --budget_factor 0.40 \
  --optimizer_enabled