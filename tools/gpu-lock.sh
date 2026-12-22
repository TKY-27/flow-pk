#!/bin/bash
# Serialises heavy GPU/CPU jobs between agents: [GPU_PRIORITY=0..9] tools/gpu-lock.sh <command...>
# Lower number goes first, then first come first served. Default 5.
#   0 blocks other tracks (world bakes)   3 short measurements and previews   7 long batches (voice, music)
# Tickets and locks whose owner process has died are reclaimed.
# Edit this file by writing a new one and moving it into place: bash reads running scripts from disk.
set -u
dir="${GPU_LOCK_DIR:-$(cd "$(dirname "$0")/.." && pwd)/.lock}"
lock="$dir/gpu"
queue="$dir/queue"
mkdir -p "$queue"
priority="${GPU_PRIORITY:-5}"
case "$priority" in [0-9]) ;; *) echo "gpu-lock: GPU_PRIORITY must be 0 to 9" >&2; exit 2 ;; esac
ticket="$queue/$priority-$(date +%s)-$$"
echo "$*" | cut -c1-200 >"$ticket"
held=0
cleanup() {
  rm -f "$ticket"
  [ "$held" = 1 ] && rm -rf "$lock"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

first_ticket() {
  local t
  for t in "$queue"/*; do # the glob sorts by priority, then time
    [ -e "$t" ] || continue
    if kill -0 "${t##*-}" 2>/dev/null; then
      echo "$t"
      return
    fi
    rm -f "$t"
  done
}

waited=0
while :; do
  if [ "$(first_ticket)" = "$ticket" ] && mkdir "$lock" 2>/dev/null; then
    held=1
    break
  fi
  owner=$(cat "$lock/pid" 2>/dev/null || echo "")
  if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then
    rm -rf "$lock"
    continue
  fi
  if [ $((waited % 60)) -eq 0 ]; then
    echo "gpu-lock: priority $priority, waiting for pid ${owner:-?} ($(cat "$lock/cmd" 2>/dev/null)), $(ls "$queue" | wc -l | tr -d ' ') in the queue" >&2
  fi
  sleep 1
  waited=$((waited + 1))
done
echo $$ >"$lock/pid"
echo "$*" | cut -c1-200 >"$lock/cmd"
rm -f "$ticket"
"$@"
