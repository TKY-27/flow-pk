# FlowPK project rules

First-person parkour thriller in the browser. The bar is a commercial release that reads as real footage. Read `docs/BIBLE.md`, `docs/ARCHITECTURE.md`, `docs/QUALITY.md` and `docs/STATE.md` before working, then `docs/CITY.md` if you touch the world.

## Direction (user, 2026-12-23)

- Brisk, without cut corners. Realistic and fun, at least on par with existing parkour games and parkour videos. `docs/FUN.md` says what that means.
- At most four agents at once. One owner per item, one pass: fix what is critical, sweep the small things in the same go, and close the item. No repeated review rounds.
- Clean up after yourself: whatever a rebuild does not need is deleted when you finish.

## Working agreements

- **Look at it.** Any visual or motion work is unfinished until you have opened rendered frames from the running game with the Read tool, compared them with photographs, written down what is wrong and fixed it. Stop when it holds beside a good existing game and beside real footage.
- Be honest in reports. State what fails, what you did not check and what you would redo. Never invent a measurement.
- Own your path (see ARCHITECTURE). Several agents share this checkout. Commit only your own files with explicit paths (`git add <paths> && git commit <paths>`), small and often. Never `git add -A`, stash, reset, or switch branches. Never push.
- End commit messages with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.
- Record durable knowledge in `docs/`, not in chat: decisions in `docs/DECISIONS.md`, defects in `docs/DEFECTS.md`, your subsystem in `docs/<subsystem>.md`. Another agent must be able to take over from the files alone.
- Only characters may be premade assets. Everything else comes from our code (decision 6). Reference media stays in `reference/media/`, uncommitted and unshipped.
- Any subagent you are told to start uses Claude Opus 5.6. By default start none.

## Machine

- Apple M5, 24 GB, shared by up to four agents. Wrap Cycles renders, bakes, local model inference and performance measurements in `tools/gpu-lock.sh <command>`. It is a queue: prefix `GPU_PRIORITY=0` for world bakes others wait on, `3` for short previews and measurements, nothing for normal jobs, `7` for long batches such as voice and music, and split those into runs of 5 minutes. Never hold it while thinking or for longer than 20 minutes at a time.
- Use your assigned dev-server port. Stop every process you start, by pid. Never use `killall` or `pkill` on Chrome, node or Blender: other agents and the user are running them.
- Disk: keep at least 70 GB free (`df -h .`). Delete what you downloaded and rejected as soon as you reject it, including model weights in `~/.cache/huggingface`. Remove only files you fetched yourself; older ones belong to the user.
- CPU: batch jobs (bots, fuzzing, texture builds) use at most 3 processes and run under `nice -n 10`, so captures and other agents stay responsive.
- Keep scripts quick. Split slow checks into independent parts and run them side by side, and aim for a minute or less per measurement unless a longer run is needed for a reliable answer.
- Close browsers after each script. Keep Blender headless: `/Applications/Blender.app/Contents/MacOS/blender -b --factory-startup -P script.py -- args`.
- The shell hook rejects long heredocs. Create files with the Write tool.
- Python runs through `uv` with the project in `pipeline/`. Downloaded archives are untrusted: unpack each into its own new directory under `vendor-eval/`, never run code from inside them, and use `python -I` for scripts that read them.
- Do not send the user's name, email or project details to outside services. No paid services.

## Commands

- `pnpm dev --port <port>`: run. `pnpm typecheck`, `pnpm test`: check.
- `node tools/shot.mjs --help`: screenshots, random viewpoints, frame sequences and video from the running game.
- `node tools/perf.mjs --help`: frame timing.
