"""uv run python test_build.py : the two pieces of timing logic that a wrong number would silently break."""
import numpy as np

import build
import treat
from lines import all_lines, check

lines = {x["id"]: x for x in all_lines()}
assert check(list(lines.values())) == []

# A directed gap lengthens the silence to exactly what the script asks and moves the later words with it.
line = lines["fell.a"]
want = float(line["attrs"]["gap"])
x = np.random.default_rng(0).standard_normal(treat.SR * 3)
x[treat.SR : int(1.3 * treat.SR)] = 0
y, times = build.hold(line, x, [[0.1, 0.5], [0.5, 1.0], [1.3, 1.6], [1.6, 1.9], [2.0, 2.4]])
assert abs(times[2][0] - times[1][1] - want) < 1e-6
assert abs(len(y) - len(x) - (want - 0.3) * treat.SR) <= 1

# Subtitles never overlap, never start before their first word and always stay at least as long as they are spoken.
line = lines["intro.01"]
words = [[w, i * 0.4, i * 0.4 + 0.35] for i, w in enumerate(build.display(line))]
cues = build.cue_times(line, words, words[-1][2])
assert len(cues) == len(line["text"]["en"]) == len(line["text"]["ja"])
assert all(a[1] <= b[0] for a, b in zip(cues, cues[1:]))
assert cues[-1][1] >= words[-1][2]
print("ok")
