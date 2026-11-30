#!/usr/bin/env bash
set -uo pipefail
status_dir=$1
channel=$2
shift 2
trap 'result=$?; echo "$result" > "$status_dir/status"; tmux wait-for -S "$channel"' EXIT
.venv/bin/python -u experiments/verification/run_verification.py "$@" 2>&1 | tee "$status_dir/runner.log"
