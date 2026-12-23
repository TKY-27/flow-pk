"""Which model and effort is each delegated Claude process really using? Reads process arguments and transcripts."""
import collections
import json
import pathlib
import re
import subprocess

ps = subprocess.run(["ps", "-Awwo", "pid=,etime=,rss=,args="], capture_output=True, text=True, check=True).stdout
for line in ps.splitlines():
    model = re.search(r"--model[ =](\S+)", line)
    if not model or "claude" not in line:
        continue
    effort = re.search(r"--effort[ =](\S+)", line)
    pid, etime, rss = line.split(None, 3)[:3]
    print(f"pid {pid:>6}  up {etime:>9}  {int(rss) // 1024:>5} MB  {model[1]}  effort={effort[1] if effort else '-'}")

logs = pathlib.Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(pathlib.Path(__file__).resolve().parents[1]))
for f in sorted(logs.glob("*.jsonl"), key=lambda p: -p.stat().st_mtime)[:14]:
    models, first = collections.Counter(), ""
    for raw in f.open(errors="replace"):
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            continue
        message = row.get("message")
        if not isinstance(message, dict):
            continue
        if message.get("model"):
            models[message["model"]] += 1
        if not first and row.get("type") == "user":
            goal = re.search(r"GOAL: (.{0,70})", json.dumps(message.get("content"), ensure_ascii=False))
            first = goal[1] if goal else "(no goal line)"
    print(f.stem[:8], dict(models), "|", first)
