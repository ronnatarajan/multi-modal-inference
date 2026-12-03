#!/usr/bin/env bash
set -eo pipefail
source /etc/profile
module load modtree/spark
cd "${SLURM_SUBMIT_DIR:?Submit from the checkout root}"
exec bash experiments/verification/start.sh "$@"
