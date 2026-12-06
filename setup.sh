#!/usr/bin/env bash
# Environment setup with uv (Python 3.12 venv + pinned packages + pinned Qwen3-Omni-30B weights).
# See README.md, "How to run this code". Options (environment variables):
#   SKIP_MODEL=1        set up the Python environment only, without the 66 GB weights download
#   PROJECT_SCRATCH=... where the venv, caches and weights go (default: .scratch/ in this folder)
set -euo pipefail
exec bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scripts/setup.sh" "$@"
