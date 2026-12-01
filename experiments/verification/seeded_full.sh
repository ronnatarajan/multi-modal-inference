#!/usr/bin/env bash
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?Submit from checkout root}"
pilot=$1
out=$2
previous=${3:-}
resume=()
if [[ "$previous" == resume ]]; then
    resume=(--resume)
elif [[ -n "$previous" ]]; then
    state=$(sacct -j "$previous" -X -n -o State | awk 'NF {print $1; exit}')
    case "$state" in
        TIMEOUT) resume=(--resume) ;;
        COMPLETED) exit 0 ;;
        *) echo "Previous job $previous ended with $state. Inspect its log before resuming." >&2; exit 1 ;;
    esac
else
    python3 experiments/verification/validate_seeded_run.py "$pilot" 2
    python3 experiments/verification/export_review.py "$pilot" "$pilot/annotation"
fi
runner=()
if [[ "${VSPI_CONSTRAINED_FLAT:-0}" == 1 ]]; then
    runner=(--flat-constrained-runner)
fi
bash experiments/verification/batch.sh "${runner[@]}" --data data/sampled100 --clips 100 --rounds 3 5 \
    --baseline results/sampled100/describe_speaker_and_surroundings_2.jsonl \
    --baseline-prompt results/sampled100/describe_speaker_and_surroundings_2.prompt.txt \
    --output "$out" "${resume[@]}"
python3 experiments/verification/validate_seeded_run.py "$out" 100
python3 experiments/verification/export_review.py "$out" "$out/annotation"
