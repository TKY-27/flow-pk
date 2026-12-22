#!/bin/bash
# Make the texture files a cast member needs, skipping those already made. Run from the project root.
#   pipeline/characters/assets.sh skins ID...      pipeline/characters/assets.sh hair STYLE...
#   pipeline/characters/assets.sh shoes SOURCE COLOUR...
set -euo pipefail
kind=$1; shift
out=src/character/assets maps=build/characters/maps
torch() { uv run --project pipeline --with torch python -I "$@"; }
pack() { node pipeline/characters/ktx2.mjs colour "$1" "$2" "${3:-170}" | tail -1; }
case $kind in
  skins) for id in "$@"; do torch pipeline/characters/skin.py tone "$id" 2>&1 | tail -1; pack "$maps/${id}_albedo.png" "$out/skin-$id.ktx2"; done ;;
  hair) for s in "$@"; do uv run --project pipeline python -I pipeline/characters/textures.py hair "$s"; pack "$maps/hair-$s.png" "$out/hair-$s.ktx2" 160; done ;;
  shoes) src=$1; shift; for c in "$@"; do uv run --project pipeline --with torch --with trimesh --with rtree python -I pipeline/characters/textures.py shoe "$src" "$c"; pack "$maps/$src-$c.png" "$out/$src-$c.ktx2" 180; done ;;
  *) echo "unknown kind $kind" >&2; exit 2 ;;
esac
