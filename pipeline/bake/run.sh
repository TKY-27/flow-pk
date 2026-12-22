#!/bin/bash
# Rebuilds the renderer test world and its light: pipeline/bake/run.sh [draft]
set -euo pipefail
cd "$(dirname "$0")/../.."
py="uv run --project pipeline python"
[ -f public/assets/sky/sky.json ] || $py pipeline/bake/atmosphere.py
$py pipeline/bake/block.py
tools/gpu-lock.sh /Applications/Blender.app/Contents/MacOS/blender -b --factory-startup --python-exit-code 1 -P pipeline/bake/bake.py -- public/assets/block build/bake/block "$@"
$py pipeline/bake/finish.py public/assets/block build/bake/block
