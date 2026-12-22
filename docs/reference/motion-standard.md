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

| Quantity | Typical | Range | Unit | Basis | Conf. | Source | Note |
|---|---|---|---|---|---|---|---|
| `top_speed_flat` | 8.0 | 7.0 to 9.0 | m/s | estimated | medium | judge | fit, skilled, not a sprinter. The cited sprint data reaches 8.99 |
| `sprint_time_constant` | 1.2 | 1.1 to 1.35 | s | cited | medium | tau | v = vmax (1 - exp(-t/tau)); cited 1.18 +- 0.07. 90 % of top speed after 2.3 tau = 2.7 s |
| `standing_long_jump` | 2.83 | 2.6 to 3.1 | m | cited | high | grospretre2016 | mean of 15 traceurs is 2.827; the range is our estimate |
| `jump_height_with_arms` | 0.59 | 0.5 to 0.7 | m | cited | high | grospretre2016 | mean 0.592; range estimated |
| `running_jump_level_gap` | 4.5 | 3.5 to 5.5 | m | estimated | low | judge | ballistics at 7 m/s and 3.1 m/s up gives 4.4 m of flight, plus reach. No traceur data found |
| `running_jump_takeoff_contact` | 120 | 110 to 220 | ms | cited | medium | iaaf2017 | 110 to 130 ms at competition speed; we measured 217 ms at jogging pace |
| `penultimate_step_change` | 6 | 0 to 12 | % | cited | medium | iaaf2017 | longer than the step before; track long jumpers |
| `last_step_change` | -9 | -19 to 0 | % | cited | medium | iaaf2017 | shorter than the penultimate; track long jumpers |
| `body_lowering_before_jump` | 9 | 5 to 12 | cm | cited | medium | nsa2010 | mostly during the penultimate flight; range estimated |
| `wall_run_height_record` | 4.0 | 3.85 to 4.0 | m | cited | medium | gwr_wall | smooth flat wall, 2009. Not a normal move |
| `wall_run_practical_ledge` | 3.0 | 2.6 to 3.5 | m | estimated | medium | judge | ledge a skilled traceur catches with one foot on the wall. 3 m is the wall in the Croft study photo |
| `wall_run_foot_gain` | 0.73 | 0.51 to 0.95 | m | cited | high | lawson2015 | extra height of the centre of mass from one wall contact, +- 1 SD |
| `wall_run_foot_contact` | 370 | 290 to 450 | ms | cited | high | lawson2015 | single contact |
| `wall_run_best_approach` | 3.0 | 2.5 to 4.0 | m/s | cited | medium | croft2019 | least total leg work. Sprinting at a wall wastes energy; range estimated |
| `wall_run_along_record` | 3.49 | 0 to 3.49 | m | cited | medium | gwr_wallh | horizontal distance along a wall, 2012. Mirror's Edge allows about 8 m (1.2 s at 7 m/s) |
| `lache_record` | 5.56 | 0 to 5.56 | m | cited | medium | gwr_lache | bar to bar |
| `lache_practical` | 2.5 | 1.5 to 3.5 | m | estimated | low | judge | no distribution of normal distances found |
| `lache_to_wall_record` | 4.9 | 0 to 4.9 | m | cited | medium | gwr_lachecat |  |
| `drop_two_feet_lab` | 2.3 | 1.7 to 2.3 | m | cited | high | croft2017 | highest box tested. Not everyone rolled, one of eleven refused above 1.7 m |
| `drop_roll_seen` | 2.5 | 2.2 to 2.9 | m | derived | medium | pov_LUjR | 0.95 s from push-off to contact at 47.5 s in the clip, assumed 2 m/s up |
| `drop_reported_extreme` | 6.1 | 0 to 6.1 | m | cited | low | croft2017 | hearsay quoted in the paper |
| `slide_entry_speed` | 6.4 | 5.8 to 7.0 | m/s | cited | high | hanson2015 | peak speed before the slide, +- 1 SD |

Speed over time from a standing start: `v = vmax * (1 - exp(-t / tau))`. With 8 m/s and 1.2 s that is 4.5 m/s after 1 s and 7.2 m/s after 2.8 s.

Last steps before a jump: the penultimate step is longer and lowers the body, the last is shorter and quick. These figures come from track long jumpers. We found no such data for precisions or vaults, and did not measure it.

## Running

Step phase is 0 at mid-stance, when the head is lowest. Stride phase covers two steps. Evaluate a curve as `offset + Σ cos[k]·cos(2πk·phase) + sin[k]·sin(2πk·phase)` with k from 1. Interpolate the table linearly in speed. Stay inside it: below 3.5 m/s use the first row's cadence with care, above 9 m/s a human is not involved.

| Speed m/s | Steps/s | Step m | Contact ms | Flight ms | Peak force BW | Centre of mass cm | Head height cos 1, 2, 3 cm | Foot sweep m | Foot fore-aft [cos, sin] 1, 2, 3 m |
|---|---|---|---|---|---|---|---|---|---|
| 3.49 | 2.66 | 1.31 | 243 | 132 | 2.43 | 9.1 | -3.71, -0.15, 0.04 | 0.85 | [0.338, -0.209] [0.045, 0.022] [-0.0, -0.003] |
| 5.17 | 3.02 | 1.71 | 188 | 143 | 2.76 | 7.9 | -3.18, -0.24, 0.03 | 0.97 | [0.354, -0.285] [0.078, 0.017] [0.005, 0.011] |
| 6.96 | 3.49 | 2.0 | 145 | 142 | 3.11 | 6.4 | -2.56, -0.26, 0.0 | 1.01 | [0.336, -0.33] [0.101, 0.002] [0.018, 0.019] |
| 8.99 | 4.39 | 2.05 | 118 | 110 | 3.04 | 4.0 | -1.6, -0.16, 0.0 | 1.06 | [0.36, -0.341] [0.102, 0.006] [0.016, 0.019] |

How it was built: stride length and contact time are cited (`dorn2012`). Force is a half sine over the contact, which gives the path of the centre of mass. Head height is that path times 0.80, the ratio between our one clean head measurement (5.7 cm at 4.7 m/s) and the model (7.1 cm). The model gives 9.1 cm at 3.5 m/s, and the literature reports about 10 cm at 2.8 m/s. The foot moves back linearly on the ground and returns on a cosine, so its swing is a construction, not a measurement.

| Curve | Phase | Offset | cos | sin | Basis | Conf. | Source | Note |
|---|---|---|---|---|---|---|---|---|
| `head_pitch_deg` | step | 0 | [1.35, 0.16] |  | measured | medium | pov_rot | nose up positive, raw median, not dependent on speed in our data (2 to 5 m/s). Phase is low confidence |
| `head_pitch_left_right_deg` | stride | 0 | [0.95] |  | measured | medium | pov_rot | difference between left and right steps. Phase not measured |
| `head_pan_deg` | stride | 0 |  | [1.75] | measured | low | pov_rot | phase not measured |
| `head_roll_deg` | stride | 0 |  | [1.1] | measured | low | pov_rot | phase not measured. Tilting toward the stance foot is an estimate |
| `head_sway_cm` | stride | 0 |  | [3.4] | measured | low | pov_ground | toward the stance foot, one window |
| `pelvis_axial_deg` | stride | 0 | [8.0] |  | cited | medium | nagahara2018 | 16 deg range at sprint; about 11 at 2.7 m/s and 12 to 13 at 3.8 m/s (pelvisrun). Reading the quoted angle as a range is our interpretation |
| `pelvis_obliquity_deg` | stride | 0 |  | [4.4] | cited | low | nagahara2018 | 8.8 deg early in the sprint, less later |
| `thorax_axial_deg` | stride | 0 | [-11.75] |  | cited | medium | nagahara2018 | 23.5 deg range at sprint, opposite to the pelvis |
| `shoulder_flexion_deg` | stride | 0 | [-35.0] |  | estimated | low | judge | 70 deg range at a run, up to 100 at a sprint. Opposite to the same side's leg. No cited value found |
| `elbow_flexion_deg` | stride | 95.0 | [15.0] |  | estimated | low | judge | more open behind the body. No cited value found |

Scale pelvis and thorax rotation down toward 70 % at a jog. Arm curves are estimates. Judge them against video.

## Head camera

| Quantity | Typical | Range | Unit | Basis | Conf. | Source | Note |
|---|---|---|---|---|---|---|---|
| `cadence_running` | 2.94 | 2.6 to 3.4 | steps/s | measured | high | pov_rot |  |
| `pitch_per_step_raw` | 2.7 | 1.6 to 5.4 | deg peak to peak | measured | medium | pov_rot | quartiles 2.3 and 3.5. Windows were chosen for a clear rhythm, so this may read high. Treadmill study: 27 deg/s peak at 2.4 m/s, about 3.4 deg |
| `pitch_per_stride_raw` | 1.9 | 0.3 to 3.5 | deg peak to peak | measured | medium | pov_rot | left and right steps differ. Never make them equal |
| `pan_per_stride_raw` | 3.5 | 0.7 to 10.9 | deg peak to peak | measured | medium | pov_rot | includes steering in some windows |
| `roll_per_stride_raw` | 2.2 | 0.6 to 10.4 | deg peak to peak | measured | medium | pov_rot |  |
| `pitch_second_harmonic_raw` | 0.32 | 0.16 to 0.66 | deg peak to peak | measured | medium | pov_rot | foot strike sharpness |
| `pitch_rate_rms_raw` | 33 | 21 to 72 | deg/s | measured | medium | pov_rot |  |
| `pan_rate_rms_raw` | 39 | 12 to 73 | deg/s | measured | medium | pov_rot |  |
| `roll_rate_rms_raw` | 27 | 17 to 82 | deg/s | measured | medium | pov_rot |  |
| `pitch_power_share_2.2_4.8Hz` | 0.63 | 0.45 to 0.88 | of 0.2 to 10 Hz | measured | medium | pov_rot | step band |
| `pan_power_share_1_2.2Hz` | 0.32 | 0.09 to 0.6 | of 0.2 to 10 Hz | measured | medium | pov_rot | stride band |
| `roll_power_share_1_2.2Hz` | 0.2 | 0.01 to 0.53 | of 0.2 to 10 Hz | measured | medium | pov_rot | stride band |
| `pitch_per_step_stabilised` | 0.4 | 0.16 to 0.5 | deg peak to peak | measured | medium | pov_stab | in-camera stabilisation removes about 85 % |
| `pan_per_stride_stabilised` | 0.33 | 0.3 to 0.44 | deg peak to peak | measured | medium | pov_stab |  |
| `roll_per_stride_stabilised` | 1.1 | 0.13 to 2.2 | deg peak to peak | measured | low | pov_stab | 2 on the head strap, 0.2 on the chest mount |
| `bob_at_4.7` | 5.7 | 5.0 to 7.0 | cm peak to peak | measured | medium | pov_ground | one window. The model gives 7.1 for the centre of mass |
| `bob_peak_literature` | 10 | 8 to 10 | cm peak to peak | cited | high | cavagna2008 | centre of mass at about 10 km/h, young adults. It falls at higher speeds |
| `sway_at_4.7` | 6.9 | 4 to 10 | cm peak to peak | measured | low | pov_ground | one window, side to side per stride; range estimated |
| `pitch_phase` | -5 | -30 to 30 | deg of step | measured | low | pov_ground | nose is highest when the head is lowest, so the aim point holds still. Two of five windows at 355 and 356 deg, three slow or walking windows scatter. Agrees with crane1997 |
| `head_angle_limit` | 20 | 0 to 20 | deg | cited | medium | pozzo1990 | pitch range of the skull over walking, running in place and hopping |
| `hand_in_view_running` | 22 | 18 to 26 | % of frames | measured | medium | pov_vis | fingers or fist at the lower edge, 100 to 200 ms per swing, rarely both together |
| `shoe_in_view_running` | 5 | 0 to 8 | % of frames | measured | low | pov_vis | only when looking down more than about 30 deg |

The ranges for raw footage are the bounds for G2. Measure the game with the same tool: record 60 fps video with the profile set to authentic, run `headmotion.py track` with `--hfov` set to minus the game's horizontal field of view, then `gait.py`.

Model: `pitch = gain_pitch · (step curve + left-right curve)`, and likewise for pan, roll and height. Add slow noise below 1 Hz (10 to 20 % of pitch power sits there) and vary each step's amplitude by about 20 % (estimated).

| Profile | Pitch | Pan | Roll | Height | Landing | Basis | Note |
|---|---|---|---|---|---|---|---|
| authentic | 1.0 | 0.7 | 0.8 | 1.0 | 1.0 | estimated | Raw amplitudes. Pan is reduced because the measured value contains steering |
| comfortable | 0.3 | 0.2 | 0.35 | 0.6 | 0.5 | estimated | Recommended default. Between raw and in-camera stabilised, which is what most viewers know as action-camera footage |
| motion_safe | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | estimated | Shake and bob must be fully removable. Keep a landing dip of the eye position only, at most 6 cm, eased, no rotation. The horizon stays level in rolls: cut or fade instead of tumbling |

- Players control the aim. Apply the nod around the aimed direction and keep its average at zero.
- Raw clips look 20 to 40° down while running, because runners watch the ground. Our player does that with the mouse. Do not force it.
- Do not add camera motion at 0.2 to 0.4 Hz. That band is the most reliable cause of sickness, although one meta-analysis also found that faster shake made viewers sicker (`vims`).
- Bob, shake and motion blur need an off switch (`xag117`). We found no published limit in centimetres or degrees for a comfortable bob. The profile gains are therefore estimates and need a player test.

## Landings

| Quantity | Typical | Range | Unit | Basis | Conf. | Source | Note |
|---|---|---|---|---|---|---|---|
| `force_precision_0.75m` | 3.2 | 2.7 to 3.7 | body weights | cited | high | puddle2013 | peak after 77 ms |
| `force_roll_0.75m` | 2.9 | 2.7 to 3.1 | body weights | cited | high | puddle2013 | peak after 80 ms; not significantly lower than precision |
| `force_heel_landing_0.75m` | 5.2 | 4.0 to 6.4 | body weights | cited | high | puddle2013 | peak after 44 ms |
| `force_traceur_0.45m` | 2.5 | 2.3 to 2.7 | body weights | cited | high | standing2015 | 25 % of body height, peak after 91 ms |
| `force_traceur_0.89m` | 3.6 | 3.2 to 4.0 | body weights | cited | high | standing2015 | 50 % of body height, peak after 56 ms |
| `head_drop` | 32 | 23 to 40 | cm | measured | medium | side | after touchdown: precision 32, kong 40, pop vault 23. Knee angle was not measurable |
| `head_lowest_after` | 230 | 200 to 270 | ms | measured | medium | side | from touchdown |
| `head_half_recovered_after` | 430 | 270 to 500 | ms | measured | medium | side | from touchdown. Holding a stick takes longer |
| `camera_kick_up` | 6 | 4 to 8 | deg | measured | medium | pov_land | nose up, 70 to 270 ms after touchdown, in three of three landings without a prior look-up |
| `camera_dip_down` | -12 | -28 to 0 | deg | measured | low | pov_land | below the pitch at contact, 230 to 370 ms after touchdown, clear in one of three (-25), -2 or none in the others |
| `camera_back_to_run_gaze` | 800 | 550 to 1000 | ms | measured | low | pov_land | after a drop with hands down |
| `camera_peak_pitch_rate` | 320 | 170 to 410 | deg/s | measured | medium | pov_land |  |

Camera sequence for a landing without a roll, as angle relative to contact: 0 ms 0°, 70 ms +4°, 130 ms +6°, 230 ms 0°, 320 ms -12° (deep landings only, seen in one of three), 550 ms back to 0°, 800 ms running gaze. Scale by impact speed. If the player already looks at the exit, drop the dip and keep the kick.

Whether a roll is needed is not a fixed height. In the laboratory, some traceurs landed 2.3 m on two feet, while heavier or less powerful ones switched to a roll earlier (`croft2017`). Use impact speed, forward speed and the space ahead.

## Verbs

Times are in milliseconds from the event named as zero. Reading error is about ±15 ms at 240 fps and ±17 ms at 60 fps, more where a hand or foot is hidden. Side views show one skilled practitioner at demonstration pace, so his contacts are long. Scale by speed: the hand can stay down only while the shoulder passes over it, about 1.2 m of travel. Prefer the POV rows where both exist.

"In view" describes a 16:9 frame from a head or mouth mount with a very wide lens (we assumed 118° horizontally). At a normal game field of view less of the body shows, so arms need to come slightly higher to read the same.

### Speed vault

240 fps side view, demonstration pace. Zero: hand touches. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| -238 | take-off foot down |
| 0 | hand down, body still behind the wall |
| 29 | take-off foot leaves |
| 533 | hand leaves, now behind the hip |
| 567 | first foot down |
| 812 | second foot down |

60 fps POV, at speed, low side vault. Zero: hand touches. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | right hand down on the far part of the ledge |
| 400 | hand leaves |

- **Head:** Stays level, passes over the hand, torso leans 20 to 40 deg to the hand side.
- **Eyes:** Ledge until the hand is down, then the exit.
- **In view:** One forearm from the lower corner on the hand side, open palm on the ledge, thumb side toward the centre. Knees and shoes sweep the lower half to the other side for 200 to 300 ms. The palm slides out of the bottom edge before it leaves the ledge.
- **Speed:** Nearly kept. At 5 m/s the hand can stay down only about 240 ms, since the arm covers about 1.2 m (derived).

### Lazy vault

240 fps side view, demonstration pace. Zero: take-off foot leaves. Measured, low confidence, `side`.

| ms | Event |
|---|---|
| -350 | near hand is already on the wall |
| 0 | take-off foot leaves |
| 517 | first foot down |
| 660 | hand leaves |
| 838 | second foot down |

- **Head:** Torso leans back and away from the wall, face turns along the direction of travel.
- **Eyes:** Hand, then landing.
- **In view:** Near hand low at the side edge, both legs rising across the frame one after the other. The free arm swings high and leaves the view.
- **Speed:** Loses speed. Used at an angle to the wall and at walking or jogging pace.

### Kong

240 fps side view, demonstration pace, from standing. Zero: both hands touch. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| 0 | both hands touch |
| 113 | feet leave the ground |
| 383 | hands leave, beside the hips |
| 758 | feet down |
| 990 | head lowest |

60 fps POV, at speed, double kong over a table. Zero: both hands touch. Measured, medium confidence, `pov_z8Gx`.

| ms | Event |
|---|---|
| -235 | take-off foot leaves |
| 0 | first hand contact |
| 130 | hands leave |
| 233 | second hand contact |
| 500 | hands leave |
| 868 | feet down |

60 fps POV, at speed, kong to a foot on the table. Zero: both hands touch. Measured, medium confidence, `pov_z8Gx`.

| ms | Event |
|---|---|
| 0 | hands down |
| 300 | hands leave |
| 330 | foot down on the table |

- **Head:** Leads. Drops toward hand height, then rises as the hands push.
- **Eyes:** Hands' target until contact, exit from the moment the hands push.
- **In view:** Both arms enter from the lower corners, reach the middle of the frame, palms flat, fingers spread, a shoulder width apart. The surface fills the view for about 200 ms. Hands run out of the bottom edge. Feet are not seen until they appear at the bottom just before landing.
- **Speed:** Horizontal speed kept, landing is the hardest of the vaults.

### Dash vault

240 fps side view, demonstration pace. Zero: both hands touch. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| -275 | take-off foot leaves |
| 0 | hands down, behind the hips, legs already over |
| 333 | hands leave |
| 413 | both feet down |
| 617 | head lowest |

- **Head:** Upright or leaning back.
- **Eyes:** Over the shoes to the landing.
- **In view:** Both legs straight out in front, shoes in the middle of the frame. Hands out of view, or only at the lower edges.
- **Speed:** Kept or slightly raised by the push. Softest landing of the vaults.

### Safety vault

240 fps side view, demonstration pace. Zero: hand touches. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| 0 | hand touches |
| 33 | take-off foot leaves |
| 758 | hand leaves |
| 767 | first foot down |

- **Head:** Low and forward over the support hand.
- **Eyes:** Hand and foot placement, then landing.
- **In view:** One straight arm down the side, the opposite foot on the ledge near the centre, the other knee passing between them.
- **Speed:** Loses the most speed, never loses contact.

### Arm jump

240 fps side view, demonstration pace, from standing. Zero: hands touch the ledge. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| -429 | feet leave |
| -54 | feet touch the wall |
| 0 | hands on the ledge |
| 163 | lowest point of the hang |

60 fps POV, at speed. Zero: hands touch the ledge. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| -400 | take-off foot leaves |
| -50 | feet touch the wall |
| 0 | hands on the ledge |
| 100 | wall fills the view |

- **Head:** Swings toward the wall and stops a forearm's length away.
- **Eyes:** Ledge all the way, then the wall.
- **In view:** Both hands reach from the upper half of the frame and close on the ledge near the horizon line. Shoes appear at the bottom centre just before the wall. After contact the head sinks, the ledge and fingers leave through the top edge and wall texture fills the frame.
- **Speed:** Goes to zero through legs first, arms second.

### Climb up

30 fps side view, real time. Zero: start of the pull. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| 0 | lowest point, arms straight |
| 800 | chest over the ledge |
| 1700 | arms straight, hips at the ledge |

60 fps POV, at speed, directly after an arm jump. Zero: start of the pull. Measured, high confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | hands on the ledge, arm jump lands |
| 700 | ledge crosses the view |
| 770 | eyes above the ledge |

60 fps POV, at speed, second take. Zero: start of the pull. Measured, high confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | hands on the ledge |
| 850 | ledge crosses the view |
| 920 | eyes above the ledge |

- **Head:** Forward over the hands as the elbows turn over.
- **Eyes:** Wall, then the ground beyond the ledge.
- **In view:** Wall texture sliding down, then the edge sweeps from top to bottom of the frame in 100 to 150 ms with strong blur, then the top surface a hand's width from the lens. Hands reappear at the lower corners, palms down, pressing.
- **Speed:** Stops. Whole move 1.5 to 2 s to standing for a good climber (estimated).

### Tic tac

240 fps side view, demonstration pace. Zero: foot touches the wall. Measured, low confidence, `side`.

| ms | Event |
|---|---|
| -60 | take-off foot leaves the ground |
| 0 | foot touches the wall |
| 200 | foot leaves the wall |
| 500 | foot down on the other side |

60 fps POV, at speed, push off a pillar. Zero: foot touches the wall. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | foot on the pillar |
| 250 | foot leaves |
| 850 | feet down, lower level |

- **Head:** Leans away from the wall by 15 to 30 deg (estimated), turns to the exit during contact.
- **Eyes:** Foot placement until 100 ms before contact, then the target.
- **In view:** One shoe climbs from the bottom edge to the lower third against the wall, knee bent. Then the wall slides out on that side and both knees show in flight.
- **Speed:** Turns speed sideways and up. One contact, not a run along the wall.

### Wall climb

240 fps side view, demonstration pace. Zero: foot touches the wall. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| 0 | foot on the wall at hip height, other foot leaves the ground within 60 ms |
| 320 | leading hand reaches the ledge |
| 400 | foot leaves the wall |
| 640 | settled in a hang |

- **Head:** Moves up, face stays a forearm from the wall.
- **Eyes:** The ledge the whole time, looking up 30 to 60 deg.
- **In view:** Arms up out of the top edge or framing it, wall texture falling fast, one knee at the bottom edge.
- **Speed:** Approach about 3 m/s is best. Faster gives no more height.

### Pop vault

240 fps side view, demonstration pace. Zero: foot touches the wall. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| 0 | foot touches the wall |
| 58 | other foot leaves the ground |
| 83 | hands on top |
| 280 | foot leaves the wall |
| 675 | hands leave |
| 1208 | feet down |

60 fps POV, at speed. Zero: foot touches the wall. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | foot on the wall |
| 120 | foot leaves |
| 133 | hands on top |
| 330 | head past the far edge, hands at the bottom of the frame |

- **Head:** Rises over the wall, then drops forward.
- **Eyes:** Top edge, then beyond it.
- **In view:** A shoe on the wall at the bottom centre, both arms over the top edge, the coping passes below the lens, both palms at the lower edge.
- **Speed:** Horizontal speed mostly lost at the foot plant, regained as height.

### Drop roll

60 fps POV, at speed, about 2.5 m. Zero: feet touch. Measured, high confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| -950 | feet leave the ledge |
| 0 | feet touch |
| 70 | hands enter the view, reaching to one side |
| 150 | hands on the ground |
| 270 | view passes the ground, sky appears |
| 330 | upside down, own legs against the sky |
| 530 | sky leaves the view |
| 600 | hand on the ground behind, pushing |
| 1000 | hand leaves |
| 1270 | eyes level, running on |

240 fps side view, demonstration pace, 8 foot drop. Zero: feet touch. Measured, low confidence, `side_drop`.

| ms | Event |
|---|---|
| 0 | feet touch |
| 480 | hands on the ground |
| 950 | shoulder on the ground |
| 1650 | foot down again |
| 2200 | standing |

- **Head:** Tucked to one side. Never touches.
- **Eyes:** Landing spot until contact, then nothing useful, then forward.
- **In view:** Straight down between two shoes. Hands come together from both lower corners. Ground rushes in, a blurred sweep, sky with both knees and a red shoe across it, ground again with one flat hand, horizon.
- **Speed:** Forward speed kept, usually with a turn of 20 to 40 deg off the line (estimated).

### Drop hands

60 fps POV, at speed, about 2 m, no roll. Zero: feet touch. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | feet touch |
| 170 | hands on the ground |
| 350 | hands leave |
| 900 | running gaze, next step |

60 fps POV, at speed, second take. Zero: feet touch. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | feet touch |
| 210 | hands on the ground |
| 350 | hands leave |
| 600 | first step out |

- **Head:** Falls 30 to 40 cm below its height at contact.
- **Eyes:** Landing spot, then the exit.
- **In view:** Shoes at the bottom centre, both palms slap down in the middle of the frame, then slide out at the bottom.
- **Speed:** About half is lost (estimated).

### Precision

240 fps side view, demonstration pace, standing jump. Zero: feet touch. Measured, high confidence, `side`.

| ms | Event |
|---|---|
| -690 | deepest crouch, arms back |
| -400 | feet leave, arms forward and up |
| 0 | feet touch |
| 270 | deepest absorption |
| 500 | half way up |
| 760 | standing height |

240 fps side view, demonstration pace, running jump. Zero: feet touch. Measured, medium confidence, `side`.

| ms | Event |
|---|---|
| -734 | take-off foot down |
| -517 | take-off foot leaves |
| 0 | feet touch |
| 190 | deepest absorption |

- **Head:** Forward of the feet in flight, over them at the stick.
- **Eyes:** Fixed on the landing edge from before take-off until contact.
- **In view:** Arms swing up through the frame at take-off and leave through the top. In flight two knees rise, then two shoes come up into the lower third and cover the target. Arms come back wide at both edges for balance.
- **Speed:** Zero in a stick. A run-through step removes the hold.

### Slide

cited, planned baseball slide. Zero: hip or leg touches the ground. Cited, high confidence, `hanson2015`.

| ms | Event |
|---|---|
| -270 | starts folding a leg |
| -160 | airborne, skimming |
| 0 | down |
| 570 | reaches the base after 570 ms |

cited, late decision. Zero: hip or leg touches the ground. Cited, high confidence, `hanson2015`.

| ms | Event |
|---|---|
| -340 | starts folding a leg |
| -100 | airborne |
| 0 | down |
| 220 | reaches the base after 220 ms |

- **Head:** Falls about 0.9 m in 250 ms and leans back (estimated).
- **Eyes:** The gap and the space behind it.
- **In view:** One leg straight ahead along the centre line, sole up, the other folded. One hand trails at a lower corner. No parkour POV take was found, so this view is estimated.
- **Speed:** Clothing on concrete or roofing brakes at 4 to 6 m/s2 (estimated). From 6.4 m/s that is 3.4 to 5 m to a stop. A dry roof does not slide like a game floor.

### Underbar

240 fps side view, demonstration pace. Zero: hands catch the bar. Measured, low confidence, `side`.

| ms | Event |
|---|---|
| 0 | hands catch the bar |
| 750 | hands release |
| 1000 | first foot down |

- **Head:** Passes under last, leaning back, face up.
- **Eyes:** Bar until the catch, then between the shoes.
- **In view:** Both hands on the bar at the top of the frame, both legs shooting forward through the gap, then the bar passes overhead very close.
- **Speed:** Mostly kept if the feet lead.

### Lache

- **Head:** Behind the hands, then thrown up and forward.
- **Eyes:** Target from the bottom of the swing on.
- **In view:** Hands on the bar at the top edge, body and legs swinging up into the lower half before release, hands leaving through the top edge.
- **Speed:** No absolute times: the only side view has an unknown capture rate. In it, bottom of swing to release lasted 1.7 times as long as the flight (measured, low confidence). Simulate a pendulum instead of using a clock.

### Balance walk

- **Head:** Quiet, level, small corrections at the hips and arms.
- **Eyes:** Along the rail. Guides disagree between the far end and half a metre ahead.
- **In view:** Rail as a line up the centre, each shoe entering at the bottom edge and landing on it, both arms at the side edges, moving in opposition.
- **Speed:** Gap: nothing measured. Mirror's Edge uses 2.45 m/s at most.

### Dismount

60 fps POV, at speed, push off a ledge. Zero: feet leave the ledge. Measured, medium confidence, `pov_LUjR`.

| ms | Event |
|---|---|
| 0 | pushes away from the ledge |
| 800 | feet touch |
| 970 | hands on the ground |

- **Head:** Looks down past the knees the whole way.
- **Eyes:** Landing spot.
- **In view:** Knees together at the bottom edge, shoes appear below them in the last 300 ms, wall sliding up at one side.
- **Speed:** Falls freely. Never slow the fall for readability.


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

| Quantity | Typical | Range | Unit | Basis | Conf. | Source | Note |
|---|---|---|---|---|---|---|---|
| `me_top_speed` | 7.2 | 7.2 to 7.2 | m/s | cited | medium | faith | Mirror's Edge 2008 |
| `me_time_to_4` | 0.4 | 0.4 to 0.4 | s | cited | medium | faith | then 5.2 m/s at 1 s, 6.5 at 3.5 s, 7.2 at 7 s |
| `me_gravity` | 16.4 | 8.0 to 16.4 | m/s2 | cited | medium | faith | from a developer comment; the config file says 8.0 and the doubling is unexplained |
| `me_jump_height` | 1.2 | 1.2 to 1.2 | m | cited | medium | faith | 6.3 m/s up, 0.77 s in the air |
| `me_air_control` | 1.5 | 1.5 to 1.5 | m/s2 | cited | medium | faith | you commit to a jump |
| `me_wallrun` | 1.2 | 1.2 to 1.2 | s | cited | medium | faith | half gravity, lifts 1.7 m |
| `me_roll_window` | 0.2 | 0.2 to 0.2 | s | cited | medium | faith | press before landing; 0.6 s lockout stops mashing |
| `me_hard_landing` | 5.3 | 5.3 to 5.3 | m | cited | medium | faith | 1.8 s without control unless rolled; fatal at 10 m |
| `me_pull_up` | 1.5 | 1.5 to 1.5 | s | cited | medium | faith |  |
| `me_slide_brake` | 1.3 | 1.3 to 1.3 | s | cited | medium | faith | from full sprint to 2.5 m/s, about 3.6 m/s2 |
| `celeste_coyote` | 100 | 83 to 100 | ms | cited | high | celeste | a 2D platformer, the best documented value |
| `celeste_buffer` | 80 | 80 to 80 | ms | cited | low | celestebuf |  |
| `dl2_pitch_per_step` | 1.2 | 1.1 to 1.2 | deg peak to peak | measured | low | game_cam | at 4.1 to 4.2 steps/s, a cadence our real clips never reached |
| `me_pitch_per_step` | 0.5 | 0.3 to 1.0 | deg peak to peak | measured | low | game_cam | Mirror's Edge and Catalyst, mostly pan and roll at 0.8 to 1 Hz from steering |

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

- `dorn2012`: Dorn, Schache, Pandy 2012, J Exp Biol 215:1944, Table 2. Stride length and contact time at four speeds. Values seen in a search extract of the publisher PDF, not in the paper itself. <https://journals.biologists.com/jeb/article/215/11/1944/10883>
- `cavagna2008`: Cavagna, Legramandi, Peyre-Tartaruga 2008, Old men running. Full text read. <https://pmc.ncbi.nlm.nih.gov/articles/PMC2596824/>
- `gazestab`: Strategies for gaze stabilization critically depend on locomotor speed (treadmill, 0.4 to 2.4 m/s). Full text read. <http://carrickinstitutenotes.s3.amazonaws.com/2019-2020+TBI+Series/TBI+1+/Flipped+classroom+/First+group+sent/Angle+of+Gaze+and+Rehab+copy/Strategies+for+Gaze+Stabilization+Critically+Depend+on+Locomotor+Speed.pdf>
- `crane1997`: Crane, Demer 1997, J Neurophysiol 78:2129. Abstract read. <https://pubmed.ncbi.nlm.nih.gov/9325380/>
- `pozzo1990`: Pozzo, Berthoz, Lefort 1990, Exp Brain Res 82:97. Search extract of the abstract. <https://link.springer.com/article/10.1007/BF00230842>
- `nagahara2018`: Nagahara et al. 2018, Kinematics of the thorax and pelvis during accelerated sprinting. Abstract read. <https://pubmed.ncbi.nlm.nih.gov/28462572/>
- `pelvisrun`: Spine and pelvis movement of elite endurance runners against speed. Search extract. <https://www.sciencedirect.com/science/article/abs/pii/S0966636216000862>
- `grospretre2016`: Grospretre, Lepers 2016, Who are the traceurs? Abstract read. The spread is probably a standard error. <https://pubmed.ncbi.nlm.nih.gov/26267256/>
- `puddle2013`: Puddle, Maulder 2013, J Sports Sci Med 12:122, Table 2, 0.75 m drop, ten traceurs. Full text read. <https://www.jssm.org/volume12/iss1/cap/jssm-12-122.pdf>
- `standing2015`: Standing, Maulder 2015, J Sports Sci Med 14:723, Table 3, ten traceurs. Full text read. <https://www.jssm.org/jssm-14-723.xml-Fulltext>
- `croft2017`: Croft, Bertram 2017, Front Psychol 8:1571, drops of 0.6 to 2.3 m. Full text read through a summariser. <https://www.frontiersin.org/articles/10.3389/fpsyg.2017.01571/full>
- `lawson2015`: Lawson 2015, honours thesis, University of Colorado. The vertical wall-run, 4 runners, 16 trials. Full text read. <https://apexmovement.com/wp-content/uploads/2017/03/Vertical_Wall_Run_Research_Paper.pdf>
- `croft2019`: Croft, Schroeder, Bertram 2019, J Exp Biol 222:jeb190983, parkour wall climb. Abstract read; the 3 m/s optimum is from a search extract. <https://pubmed.ncbi.nlm.nih.gov/30446542/>
- `hanson2015`: Hanson, Hsieh 2015, ISBS, feet-first baseball slides, five players. Full text read. <https://isbs2015.sciencesconf.org/58888/PLANNED_AND_UNPLANNED_BASEBALL_FEET_Revised.pdf>
- `gwr_wall`: Guinness World Records, highest vertical wall run, 2009. Search extract. <https://www.guinnessworldrecords.com/world-records/highest-wall-run-vertically-and-unassisted>
- `gwr_wallh`: Guinness World Records, farthest wall running, 2012. Search extract. <https://www.guinnessworldrecords.com/world-records/farthest-distance-wall-running-(parkour)>
- `gwr_lache`: Guinness World Records, farthest lache, male, 2020. Search extract. <https://www.guinnessworldrecords.com/world-records/longest-distance-swung-between-two-bars-(parkour)>
- `gwr_lachecat`: Guinness World Records, farthest lache cat leap, 2021. Search extract. <https://www.guinnessworldrecords.com/world-records/118105-farthest-distance-lache-cat-leap-bar-to-wall>
- `iaaf2017`: Biomechanical report, IAAF World Championships 2017, men's long jump. Search extract. <https://www.researchgate.net/publication/326478355>
- `nsa2010`: New Studies in Athletics 1/2010, preparation of the long jump take-off. Search extract. <https://worldathletics.org/download/downloadnsa?filename=5ea7964b-d38a-4845-ba3f-768cecbbfd76.pdf>
- `tau`: Sprint profile, 1080 Sprint device, 40 m, SPSR 163. Search extract. <https://sportperfsci.com/wp-content/uploads/2022/04/SPSR-163_Komino.pdf>
- `faith`: faith-runner, a reimplementation of Mirror's Edge (2008) that reads constants from the game files and decompiled code. README and locomotion.rs read at commit 2e8b92d. A fan project, not the developer. <https://github.com/tnrjns/faith-runner>
- `celeste`: Celeste Player.cs, JumpGraceTime, published by its developer. Search extract. <https://github.com/NoelFB/Celeste/blob/master/Source/Player/Player.cs>
- `celestebuf`: Celeste jump buffer from decompiled Input.cs, quoted in a third-party issue. Search extract. <https://github.com/cybrid-systems/aura-runner/issues/77>
- `dl2`: How Dying Light 2 solves four problems with first-person parkour, 2020, a repost. Search extract, no values given. <https://se7en.ws/how-dying-light-2-solves-four-problems-with-first-person-parkour/?lang=en>
- `xag117`: Xbox Accessibility Guideline 117. Search extract. <https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/117>
- `vims`: Visual factors in cybersickness, survey and meta-analysis. Search extract. <https://brill.com/view/journals/msr/aop/article-10.1163-22134808-bja10181/article-10.1163-22134808-bja10181.xml>
- `climbtut`: Practitioner climb-up tutorials: Ryan Ford, Explore Parkour, Breaking Muscle. Search extract. <https://ryanmford.medium.com/intro-to-climb-up-strength-skill-training-5fc4270fc708>
- `beamtut`: Beam and rail walking guides. They disagree on how far ahead to look. Search extract. <https://parkourchase.com/2026/09/23/rail-and-ledge-walking-building-real-balance/>
- `pov_rot`: Our rotation tracking of 16 running windows of 2.5 s from 5 unstabilised head or mouth mount videos (gait.py). <https://www.youtube.com/watch?v=6ojPzimBnhw>
- `pov_ground`: Our ground-plane tracking, one clean window at 4.7 m/s, mouth mount, assumed eye height 1.60 m (gait.py). <https://www.youtube.com/watch?v=z8GxN8DoJbw&t=61>
- `pov_stab`: Our rotation tracking of 4 windows with in-camera stabilisation: head strap and chest mount. <https://www.youtube.com/watch?v=RALsdzdTe8Q>
- `pov_land`: Our integration of camera rotation around four landings (landing.py). <https://www.youtube.com/watch?v=LUjR7gWmBvY>
- `pov_LUjR`: Frame reading at 60 fps, POV, Sergio iafrate. <https://www.youtube.com/watch?v=LUjR7gWmBvY>
- `pov_z8Gx`: Frame reading at 60 fps, mouth mount, Brad Campbell. <https://www.youtube.com/watch?v=z8GxN8DoJbw>
- `pov_dtQ5`: Frame reading at 60 fps, POV, Sergio iafrate. <https://www.youtube.com/watch?v=dtQ5OgTJLNk>
- `pov_vis`: Our count of frames with a hand or shoe in view during steady running, 94 sampled frames, 2 clips. <https://www.youtube.com/watch?v=6ojPzimBnhw&t=153>
- `side`: Frame reading of London Parkour side views, 240 fps capture confirmed by free fall (gravity.py: 209, 235, 245), one practitioner at demonstration pace. <https://www.youtube.com/@londonparkour>
- `side_drop`: Frame reading, Fight or Flight Academy, 8 foot drop to roll, about 240 fps by free fall (234 to 282). <https://www.youtube.com/watch?v=9bRxMx-hmV0>
- `side_lache`: Frame reading, Hollywood Freerunner. Capture rate unknown, so only ratios are used. <https://www.youtube.com/watch?v=S4C2pWOoZrk>
- `game_cam`: Our rotation tracking of game footage. The game's field of view is assumed, so angles are good to about 20 %. <https://www.youtube.com/watch?v=48OzyRuIpPw>
- `model`: Spring-mass step model: half-sine ground force over the cited contact time (standard.py).
- `judge`: Judgement of the author of this file. Test it with players.
