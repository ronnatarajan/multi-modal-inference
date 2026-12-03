#!/usr/bin/env bash
# Run one experiment in the repository's shared tmux session.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[[ -n "${SLURM_JOB_ID:-}" && "$(uname -m)" == aarch64 ]] || {
    echo 'Start a Slurm Spark allocation first.' >&2
    exit 1
}
if tmux has-session -t '=vlm' 2>/dev/null; then
    echo 'Session vlm exists. Inspect it on this node before starting any runner.' >&2
    exit 1
fi
if pgrep -u "$USER" -f '[p]ython .*(run_baseline|run_temporal|run_verification|smoke_test)\.py|[V]LLM::EngineCore'; then
    echo 'A model process already exists on this node.' >&2
    exit 1
fi
# Keep the Slurm batch job alive until the runner finishes and return its status.
source scripts/env.sh
status_dir=$(mktemp -d)
echo "Runner log: $status_dir/runner.log"
channel="verification-${SLURM_JOB_ID}-$$"
printf -v cmd '%q ' bash experiments/verification/worker.sh "$status_dir" "$channel" "$@"
tmux new-session -d -s vlm "$cmd"
tmux wait-for "$channel"
cat "$status_dir/runner.log"
read -r status < "$status_dir/status"
exit "$status"
