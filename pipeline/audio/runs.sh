#!/bin/bash
# Whole bot runs through the real mix, as stems, then the study of them. Needs pipeline/audio/serve.sh.
# pipeline/audio/runs.sh bot:1:normal:average:ines bot:3:easy:expert:tomas bot:5:hard:average:noor
# One page at a time and at batch priority: a page holds the whole city.
cd "$(dirname "$0")/../.."
for take in "$@"; do
  GPU_PRIORITY=7 tools/gpu-lock.sh node pipeline/audio/render_bed.mjs --port "${PORT:-5176}" --takes "$take" --stems true --out build/audio/runs 2>&1 | grep -v "simulation events\|gpu-lock" | cut -c1-120
done
cd pipeline && uv run python -m audio.check_run "$@"
