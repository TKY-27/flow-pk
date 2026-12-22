#!/bin/bash
# Rebuilds every shipped audio asset from code and proves it. From anywhere: pipeline/audio/build.sh
# About a minute. Needs uv, node and ffmpeg with libopus on macOS (aac_at). No downloads, no recordings.
set -euo pipefail
cd "$(dirname "$0")/.."
for group in foley world beds ir score; do uv run python -m audio.bank "$group"; done
uv run python -m audio.rirs
uv run python -m audio.check_tuning
cd ..
node pipeline/audio/render_kernels.mjs build/audio/kernels
node_modules/.bin/vitest run src/audio
