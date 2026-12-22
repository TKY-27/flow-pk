#!/bin/bash
# Records, then judges, in slices of under 5 minutes at the lowest priority, so world bakes and measurements go in between.
# Usage: pipeline/voice/session.sh [perform.py options]
cd "$(dirname "$0")" || exit 1
export GPU_PRIORITY=7
for step in record judge; do
  while true; do
    ../../tools/gpu-lock.sh uv run python perform.py $step "$@"
    code=$?
    [ $code -eq 3 ] || break
    sleep 2
  done
  [ $code -eq 0 ] || exit $code
done
