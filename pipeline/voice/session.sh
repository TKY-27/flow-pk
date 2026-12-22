#!/bin/bash
# Records and judges in lock-friendly slices: pipeline/voice/session.sh [perform.py options]
cd "$(dirname "$0")" || exit 1
while true; do
  ../../tools/gpu-lock.sh uv run python perform.py record "$@"
  code=$?
  [ $code -eq 3 ] || break
  sleep 5
done
[ $code -eq 0 ] && ../../tools/gpu-lock.sh uv run python perform.py judge "$@"
