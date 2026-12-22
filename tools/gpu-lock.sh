#!/bin/bash
# Serialises heavy GPU/CPU jobs between agents: tools/gpu-lock.sh <command...>
# A lock whose owner process has died is reclaimed.
set -u
dir="$(cd "$(dirname "$0")/.." && pwd)/.lock"
lock="$dir/gpu"
mkdir -p "$dir"
waited=0
until mkdir "$lock" 2>/dev/null; do
  owner=$(cat "$lock/pid" 2>/dev/null || echo "")
  if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then
    rm -rf "$lock"
    continue
  fi
  if [ $((waited % 60)) -eq 0 ]; then
    echo "gpu-lock: waiting for pid ${owner:-?} ($(cat "$lock/cmd" 2>/dev/null))" >&2
  fi
  sleep 2
  waited=$((waited + 2))
done
echo $$ >"$lock/pid"
echo "$*" | cut -c1-200 >"$lock/cmd"
trap 'rm -rf "$lock"' EXIT
trap 'exit 130' INT TERM
"$@"
