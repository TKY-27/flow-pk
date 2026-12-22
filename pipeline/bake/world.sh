#!/bin/bash
# Bakes and finishes the light of the city in three turns at the GPU queue: pipeline/bake/world.sh [draft]
# About 15 minutes for the final quality on an M5. Freeze public/assets/world until it ends, then commit the light with the world.
set -euo pipefail
cd "$(dirname "$0")/../.."
export GPU_PRIORITY=0
world=public/assets/world
out=build/bake/world-${1:-final}
rm -rf "$out"
bake() { tools/gpu-lock.sh /Applications/Blender.app/Contents/MacOS/blender -b --factory-startup --python-exit-code 1 -P pipeline/bake/bake.py -- $world "$out" "$@"; }
bake ${1:-} --only lightmaps,probes --pages lm0,lm1,lm2
bake ${1:-} --only lightmaps,reflections --pages lm3,lm4
bake ${1:-} --only lightmaps --pages lm5,lm6,lm7 --spp $([ "${1:-}" = draft ] && echo 32 || echo 256)
uv run --project pipeline python pipeline/bake/finish.py $world "$out"
