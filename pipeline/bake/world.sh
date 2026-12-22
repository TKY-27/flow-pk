#!/bin/bash
# Lights whatever changed in the city since the last bake:
#   pipeline/bake/world.sh                    what is missing or out of date
#   pipeline/bake/world.sh --all              everything
#   pipeline/bake/world.sh --only q14_2,q15_1 these chunks, whether they changed or not
#   add --draft for a quick, noisy version    WORLD=public/assets/block for another world folder
# It works on a frozen copy, so the world may be exported again meanwhile: run it again and only the difference is lit.
# It takes the GPU for turns of about eight minutes and writes each block as soon as it is done; stop and restart it at will.
set -euo pipefail
cd "$(dirname "$0")/../.."
export GPU_PRIORITY="${GPU_PRIORITY:-0}"
world="${WORLD:-public/assets/world}"
work="build/bake/$(basename "$world")-blocks"
py="uv run --project pipeline python"
mkdir -p "$work"
rm -rf "$work/frozen" "$work/raw"
cp -Rc "$world" "$work/frozen"
[ -f public/assets/sky/sky.json ] || $py pipeline/bake/atmosphere.py
$py pipeline/bake/plan.py "$work/frozen" "$world" "$work/jobs" "$@"
while compgen -G "$work/jobs/*.json" >/dev/null; do
  tools/gpu-lock.sh /Applications/Blender.app/Contents/MacOS/blender -b --factory-startup --python-exit-code 1 \
    -P pipeline/bake/bake.py -- "$work/frozen" "$work/jobs" "$work/raw" 480 | { grep -E "^(block|scene|turn|  )|Error|error" || true; }
  $py pipeline/bake/finish.py "$work/jobs" "$work/raw" "$world"
done
rm -rf "$work/frozen"
echo "light is up to date: $(du -sh "$world/light" | cut -f1) in $world/light"
