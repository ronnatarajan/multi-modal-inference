#!/usr/bin/env bash
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?Submit from the checkout root}"
[[ -n "${SLURM_JOB_ID:-}" ]] || { echo "Run inside Scholar Slurm" >&2; exit 1; }
set +u
source /etc/profile
module load modtree/spark
set -u
source scripts/env.sh
out=$1
python3 scripts/prepare_annotated_decide.py "$out"
{
  for condition in supported_only labeled; do
    for prompt in prompts/decide.txt prompts/decide/d4_both_orders.txt; do
      printf '%s %s\n' "$out/v3_$condition.jsonl" "$prompt"
    done
  done
} | .venv/bin/python -u scripts/run_decide.py
python3 scripts/check_annotated_decide.py "$out"
