#!/bin/bash
# Independent listening test on the shipped files. pipeline/audio/listen.sh [class ...] limits the printed rows.
set -e
cd "$(dirname "$0")/.."
node audio/render_kernels.mjs ../build/audio/kernels | grep CLIPPED || true
uv run python -m audio.export_ear ${EAR:-}
../tools/gpu-lock.sh uv run audio/ear.py ../build/audio/ear ../build/audio/ear.json 2>/dev/null | grep -E "$(IFS='|'; echo "${*:-OURS}")"
