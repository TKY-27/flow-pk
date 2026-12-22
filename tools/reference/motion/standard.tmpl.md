# Motion standard

The target for movement, animation and camera, and the reference for gate G2. `motion-standard.json` holds the same numbers. Both files are generated: edit `tools/reference/motion/standard.py` (numbers) or `standard.tmpl.md` (prose) and run `uv run tools/reference/motion/standard.py`.

**Basis** says where a number comes from. *Measured*: we read it from footage. *Cited*: a source states it. *Derived*: computed from measured or cited numbers. *Estimated*: judgement without direct evidence. Treat estimates as starting points and replace them when you learn more.

## What matters most

1. **The head pitches to protect the aim point.** In raw head-mounted running, the camera nods about 2.7° per step. The nose is highest when the head is lowest, so distant things stay almost still while near ground jumps. A bob that only moves the camera up and down, or nods in the wrong phase, looks like a game.
2. **People know stabilised footage.** In-camera stabilisation removes about 85 % of the nod, down to 0.4°. The full raw value will look violent on a monitor. Offer it, but do not make it the default.
3. **Bob shrinks as speed rises.** The body bounces most near 3 m/s and least at a sprint. Cadence rises only from 2.7 to 3.5 steps/s between 3.5 and 7 m/s. Games that speed up and enlarge the bob together have it backwards.
4. **Left and right steps differ.** The stride-rate part of the nod is about two thirds of the step-rate part. Perfect symmetry is a tell.
5. **Hands arrive early and stay long.** Hand contact lasts 250 to 500 ms in most vaults. The palm leaves the picture before it leaves the wall.
6. **A landing is a sequence.** Force peaks after about 80 ms, the nose kicks up 4 to 8° in the first 70 to 270 ms, the head is lowest near 230 ms and half recovered near 430 ms. After a big drop, hands touch the ground at 150 to 210 ms.
7. **The eyes lead.** Gaze is on the contact point until just before contact, then already on the exit. In one fast exit the view began to rise about 180 ms before the feet touched.
8. **Real wall runs are short.** One foot, about 370 ms, about 0.7 m of extra height. The record along a wall is 3.49 m.

## Human performance envelope

{{envelope}}

Speed over time from a standing start: `v = vmax * (1 - exp(-t / tau))`. With 8 m/s and 1.2 s that is 4.5 m/s after 1 s and 7.2 m/s after 2.8 s.

Last steps before a jump: the penultimate step is longer and lowers the body, the last is shorter and quick. These figures come from track long jumpers. We found no such data for precisions or vaults, and did not measure it.

## Running

Step phase is 0 at mid-stance, when the head is lowest. Stride phase covers two steps. Evaluate a curve as `offset + Σ cos[k]·cos(2πk·phase) + sin[k]·sin(2πk·phase)` with k from 1. Interpolate the table linearly in speed. Stay inside it: below 3.5 m/s use the first row's cadence with care, above 9 m/s a human is not involved.

{{gait}}

How it was built: stride length and contact time are cited (`dorn2012`). Force is a half sine over the contact, which gives the path of the centre of mass. Head height is that path times 0.80, the ratio between our one clean head measurement (5.7 cm at 4.7 m/s) and the model (7.1 cm). The model gives 9.1 cm at 3.5 m/s, and the literature reports about 10 cm at 2.8 m/s. The foot moves back linearly on the ground and returns on a cosine, so its swing is a construction, not a measurement.

{{curves}}

Scale pelvis and thorax rotation down toward 70 % at a jog. Arm curves are estimates. Judge them against video.

## Head camera

{{head}}

The ranges for raw footage are the bounds for G2. Measure the game with the same tool: record 60 fps video with the profile set to authentic, run `headmotion.py track` with `--hfov` set to minus the game's horizontal field of view, then `gait.py`.

Model: `pitch = gain_pitch · (step curve + left-right curve)`, and likewise for pan, roll and height. Add slow noise below 1 Hz (10 to 20 % of pitch power sits there) and vary each step's amplitude by about 20 % (estimated).

{{profiles}}

- Players control the aim. Apply the nod around the aimed direction and keep its average at zero.
- Raw clips look 20 to 40° down while running, because runners watch the ground. Our player does that with the mouse. Do not force it.
- Do not add camera motion at 0.2 to 0.4 Hz. That band is the most reliable cause of sickness, although one meta-analysis also found that faster shake made viewers sicker (`vims`).
- Bob, shake and motion blur need an off switch (`xag117`). We found no published limit in centimetres or degrees for a comfortable bob. The profile gains are therefore estimates and need a player test.

## Landings

{{landing}}

Camera sequence for a landing without a roll, as angle relative to contact: 0 ms 0°, 70 ms +4°, 130 ms +6°, 230 ms 0°, 320 ms -12° (deep landings only, seen in one of three), 550 ms back to 0°, 800 ms running gaze. Scale by impact speed. If the player already looks at the exit, drop the dip and keep the kick.

Whether a roll is needed is not a fixed height. In the laboratory, some traceurs landed 2.3 m on two feet, while heavier or less powerful ones switched to a roll earlier (`croft2017`). Use impact speed, forward speed and the space ahead.

## Verbs

Times are in milliseconds from the event named as zero. Reading error is about ±15 ms at 240 fps and ±17 ms at 60 fps, more where a hand or foot is hidden. Side views show one skilled practitioner at demonstration pace, so his contacts are long. Scale by speed: the hand can stay down only while the shoulder passes over it, about 1.2 m of travel. Prefer the POV rows where both exist.

"In view" describes a 16:9 frame from a head or mouth mount with a very wide lens (we assumed 118° horizontally). At a normal game field of view less of the body shows, so arms need to come slightly higher to read the same.

{{verbs}}

## When it goes slightly wrong

Seen in the POV clips:

- **Heavy landing:** both hands go to the ground 150 to 210 ms after the feet and stay there 130 to 200 ms. This was common on the larger drops we looked at, even in polished edits. It is a normal way to land hard, not a failure.

From practitioner material, not measured by us:

- **Short arm jump:** feet first, high and flat into the wall. Slipping comes from pushing down the wall instead of into it (`climbtut`). Fingers may catch where palms were planned, which costs a slower climb-up.
- **Elbows on the ledge** is the common beginner's climb-up. It is slow and hurts, and it works as a visible low-energy variant (`climbtut`).

Estimated, for tuning:

- **Landing off balance:** the runner does not stop. The next step comes early and wide, and the arms open to both edges of the view.
- **Precision short by up to 5 cm:** hips drop, arms circle forward, 300 to 500 ms lost. **Long by up to 5 cm:** one step through. **More than 10 cm short:** shins meet the edge. Turn it into a hang or a fall, never into a slide to the correct place.

We did not find footage good enough to time these recoveries. Treat this section as the weakest for numbers.

## Lessons from games

{{games}}

- **Why Mirror's Edge has weight:** it gives 4 m/s after 0.4 s, so it responds at once, but the last 0.7 m/s take 3.5 s, so speed is worth protecting. Air control is tiny. Gravity is 1.7 times real, which keeps a 1.2 m jump down to 0.77 s. A real 0.59 m jump lasts 0.69 s under real gravity, so honest jumps do not need extra gravity.
- **Floaty** comes from a high jump under low gravity, strong air steering and no compression on landing. Fix the height and the landing before you touch gravity.
- **Sticky** comes from snapping to ledges, losing control during canned moves, and inputs that do nothing. Mirror's Edge ignores jump while sliding and freezes you for 1.8 s after a hard landing.
- **Coyote time and buffering:** the only documented values we found are Celeste's 100 ms and 80 ms. Dying Light 2 uses coyote time, automatic low climbs and air correction toward the predicted landing (`dl2`), without published values. For first person start with 100 ms coyote time and 150 ms buffering (estimated), and say so in the assistance setting. A runner at 7 m/s covers 0.7 m in 100 ms, so move the take-off back to the edge in the animation instead of showing a step on air.
- **Camera:** Mirror's Edge and Catalyst keep the per-step nod near 0.5°, close to stabilised footage. Dying Light 2 uses about 1.2° at more than 4 steps/s, faster than any real run we measured.
- Ghostrunner, Rooftops & Alleys, Bodycam and Unrecord were viewed but not measured. Unrecord and Bodycam sell realism with lens distortion, exposure lag and a camera that is not locked to the aim, more than with bob.

## Ten mistakes that make first-person parkour look fake

Ranked by our judgement, with the number to check.

1. Bob without counter-pitch, or in the wrong phase. The nose must be up when the head is down.
2. Bob that grows with speed. It must shrink above 3.5 m/s.
3. Cadence tied to speed in proportion. Steps get longer first: 1.3 m at 3.5 m/s, 2.0 m at 7 m/s.
4. Hands that touch for one or two frames. Contact lasts 250 to 500 ms, and the palm stays put in the world while the body passes.
5. Hands always in view while running. Real footage shows a hand in about one frame of five, and rarely both.
6. Landings as one symmetric dip. The kick comes first, then the drop, then a slower recovery.
7. Gaze locked to the horizon. The view goes to the contact point and leaves it early.
8. Perfect left-right symmetry and identical steps.
9. Wall runs that last seconds, hang time in jumps, and speed that survives everything.
10. Body parts that vanish. Knees and shoes must show in drops, precisions and rolls, attached to the same body that casts the shadow.

## Method and limits

- 56 clips, listed in `tools/reference/motion/clips.json`. Fetch them with `fetch.py`. They stay in `reference/media/motion/`, uncommitted. To repeat the head measurements: `xargs -P 6 -L1 sh -c 'uv run -q tools/reference/motion/headmotion.py track $0 --from $1 --to $2' < tools/reference/motion/segments.txt`, then `uv run tools/reference/motion/gait.py`.
- `headmotion.py` tracks features between frames. It takes rotation from the essential matrix and, where flat ground is in view, speed and height from the ground plane. `selftest` recovers a synthetic 6 m/s run within 1 % in speed, 4 % in vertical speed and 1 % in pitch amplitude.
- The lens angle is assumed. The residual did not single out a value, so all measured angles share an unknown scale error (15 % is our guess).
- Of the footage scanned, only 16 rotation windows and one good ground window passed the quality test for running without stabilisation. No window covers a sprint above 5 m/s. Everything about the head above that speed is modelled.
- Some of the "raw" clips are edited videos and may carry light stabilisation we cannot detect.
- Knee flexion by drop height is missing. The papers that hold it were not accessible.
- Slides, laches, underbars and balance walking have no first-person take at speed.
- "Search extract" in the source list means that we read a search tool's summary, not the document. Check it before you rely on it for a decision that is hard to undo.

## Sources

{{sources}}
