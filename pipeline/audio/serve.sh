#!/bin/bash
# (Re)starts the audio dev server on port 5176. Stop it with: kill $(cat build/audio/vite.pid)
cd "$(dirname "$0")/../.."
mkdir -p build/audio
[ -f build/audio/vite.pid ] && kill "$(cat build/audio/vite.pid)" 2>/dev/null && sleep 1
nohup node_modules/.bin/vite --config pipeline/audio/vite.config.ts --port "${PORT:-5176}" --strictPort >build/audio/vite.log 2>&1 &
echo $! >build/audio/vite.pid
until curl -s -o /dev/null "http://127.0.0.1:${PORT:-5176}/"; do sleep 0.3; done
