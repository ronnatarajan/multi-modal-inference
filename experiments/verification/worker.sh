#!/usr/bin/env bash
set -uo pipefail
status_dir=$1
channel=$2
shift 2
trap 'result=$?; echo "$result" > "$status_dir/status"; tmux wait-for -S "$channel"' EXIT
runner=run_verification.py
if [[ "${1:-}" == --timeline-runner ]]; then
    runner=run_timeline.py
    shift
elif [[ "${1:-}" == --flat-constrained-runner ]]; then
    runner=run_flat_constrained.py
    shift
fi
.venv/bin/python -u "experiments/verification/$runner" "$@" 2>&1 | tee "$status_dir/runner.log"
