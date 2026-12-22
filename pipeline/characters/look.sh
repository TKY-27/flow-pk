#!/bin/bash
# Fit pictures for one or more view directories: pipeline/characters/look.sh DIR...
/Applications/Blender.app/Contents/MacOS/blender -b --factory-startup -P "$(dirname "$0")/fit_look.py" -- "$@" 2>&1 | grep -E 'Error|Traceback|line '
for d in "$@"; do ffmpeg -y -loglevel error -i "$d/fit_a.png" -i "$d/fit_b.png" -filter_complex vstack "$d/fit.png"; done
