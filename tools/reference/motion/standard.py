# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Single source of the motion standard. Renders docs/reference/motion-standard.json and motion-standard.md.

uv run tools/reference/motion/standard.py          edit the data here or the prose in standard.tmpl.md, then run this

kind: measured (by us, from footage), cited (a source states it), derived (computed from cited or measured numbers),
      estimated (judgement, no direct evidence). confidence: high, medium, low.
"""
import json
import re
from math import pi
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[2] / "docs/reference"
YT = "https://www.youtube.com/watch?v="

SOURCES = {
    "dorn2012": ("Dorn, Schache, Pandy 2012, J Exp Biol 215:1944, Table 2. Stride length and contact time at four speeds. Values seen in a search extract of the publisher PDF, not in the paper itself", "https://journals.biologists.com/jeb/article/215/11/1944/10883"),
    "cavagna2008": ("Cavagna, Legramandi, Peyre-Tartaruga 2008, Old men running. Full text read", "https://pmc.ncbi.nlm.nih.gov/articles/PMC2596824/"),
    "gazestab": ("Strategies for gaze stabilization critically depend on locomotor speed (treadmill, 0.4 to 2.4 m/s). Full text read", "http://carrickinstitutenotes.s3.amazonaws.com/2019-2020+TBI+Series/TBI+1+/Flipped+classroom+/First+group+sent/Angle+of+Gaze+and+Rehab+copy/Strategies+for+Gaze+Stabilization+Critically+Depend+on+Locomotor+Speed.pdf"),
    "crane1997": ("Crane, Demer 1997, J Neurophysiol 78:2129. Abstract read", "https://pubmed.ncbi.nlm.nih.gov/9325380/"),
    "pozzo1990": ("Pozzo, Berthoz, Lefort 1990, Exp Brain Res 82:97. Search extract of the abstract", "https://link.springer.com/article/10.1007/BF00230842"),
    "nagahara2018": ("Nagahara et al. 2018, Kinematics of the thorax and pelvis during accelerated sprinting. Abstract read", "https://pubmed.ncbi.nlm.nih.gov/28462572/"),
    "pelvisrun": ("Spine and pelvis movement of elite endurance runners against speed. Search extract", "https://www.sciencedirect.com/science/article/abs/pii/S0966636216000862"),
    "grospretre2016": ("Grospretre, Lepers 2016, Who are the traceurs? Abstract read. The spread is probably a standard error", "https://pubmed.ncbi.nlm.nih.gov/26267256/"),
    "puddle2013": ("Puddle, Maulder 2013, J Sports Sci Med 12:122, Table 2, 0.75 m drop, ten traceurs. Full text read", "https://www.jssm.org/volume12/iss1/cap/jssm-12-122.pdf"),
    "standing2015": ("Standing, Maulder 2015, J Sports Sci Med 14:723, Table 3, ten traceurs. Full text read", "https://www.jssm.org/jssm-14-723.xml-Fulltext"),
    "croft2017": ("Croft, Bertram 2017, Front Psychol 8:1571, drops of 0.6 to 2.3 m. Full text read through a summariser", "https://www.frontiersin.org/articles/10.3389/fpsyg.2017.01571/full"),
    "lawson2015": ("Lawson 2015, honours thesis, University of Colorado. The vertical wall-run, 4 runners, 16 trials. Full text read", "https://apexmovement.com/wp-content/uploads/2017/03/Vertical_Wall_Run_Research_Paper.pdf"),
    "croft2019": ("Croft, Schroeder, Bertram 2019, J Exp Biol 222:jeb190983, parkour wall climb. Abstract read; the 3 m/s optimum is from a search extract", "https://pubmed.ncbi.nlm.nih.gov/30446542/"),
    "hanson2015": ("Hanson, Hsieh 2015, ISBS, feet-first baseball slides, five players. Full text read", "https://isbs2015.sciencesconf.org/58888/PLANNED_AND_UNPLANNED_BASEBALL_FEET_Revised.pdf"),
    "gwr_wall": ("Guinness World Records, highest vertical wall run, 2009. Search extract", "https://www.guinnessworldrecords.com/world-records/highest-wall-run-vertically-and-unassisted"),
    "gwr_wallh": ("Guinness World Records, farthest wall running, 2012. Search extract", "https://www.guinnessworldrecords.com/world-records/farthest-distance-wall-running-(parkour)"),
    "gwr_lache": ("Guinness World Records, farthest lache, male, 2020. Search extract", "https://www.guinnessworldrecords.com/world-records/longest-distance-swung-between-two-bars-(parkour)"),
    "gwr_lachecat": ("Guinness World Records, farthest lache cat leap, 2021. Search extract", "https://www.guinnessworldrecords.com/world-records/118105-farthest-distance-lache-cat-leap-bar-to-wall"),
    "iaaf2017": ("Biomechanical report, IAAF World Championships 2017, men's long jump. Search extract", "https://www.researchgate.net/publication/326478355"),
    "nsa2010": ("New Studies in Athletics 1/2010, preparation of the long jump take-off. Search extract", "https://worldathletics.org/download/downloadnsa?filename=5ea7964b-d38a-4845-ba3f-768cecbbfd76.pdf"),
    "tau": ("Sprint profile, 1080 Sprint device, 40 m, SPSR 163. Search extract", "https://sportperfsci.com/wp-content/uploads/2022/04/SPSR-163_Komino.pdf"),
    "faith": ("faith-runner, a reimplementation of Mirror's Edge (2008) that reads constants from the game files and decompiled code. README and locomotion.rs read at commit 2e8b92d. A fan project, not the developer", "https://github.com/tnrjns/faith-runner"),
    "celeste": ("Celeste Player.cs, JumpGraceTime, published by its developer. Search extract", "https://github.com/NoelFB/Celeste/blob/master/Source/Player/Player.cs"),
    "celestebuf": ("Celeste jump buffer from decompiled Input.cs, quoted in a third-party issue. Search extract", "https://github.com/cybrid-systems/aura-runner/issues/77"),
    "dl2": ("How Dying Light 2 solves four problems with first-person parkour, 2020, a repost. Search extract, no values given", "https://se7en.ws/how-dying-light-2-solves-four-problems-with-first-person-parkour/?lang=en"),
    "xag117": ("Xbox Accessibility Guideline 117. Search extract", "https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/117"),
    "vims": ("Visual factors in cybersickness, survey and meta-analysis. Search extract", "https://brill.com/view/journals/msr/aop/article-10.1163-22134808-bja10181/article-10.1163-22134808-bja10181.xml"),
    "climbtut": ("Practitioner climb-up tutorials: Ryan Ford, Explore Parkour, Breaking Muscle. Search extract", "https://ryanmford.medium.com/intro-to-climb-up-strength-skill-training-5fc4270fc708"),
    "beamtut": ("Beam and rail walking guides. They disagree on how far ahead to look. Search extract", "https://parkourchase.com/2026/09/23/rail-and-ledge-walking-building-real-balance/"),
    "pov_rot": ("Our rotation tracking of 16 running windows of 2.5 s from 5 unstabilised head or mouth mount videos (gait.py)", f"{YT}6ojPzimBnhw"),
    "pov_ground": ("Our ground-plane tracking, one clean window at 4.7 m/s, mouth mount, assumed eye height 1.60 m (gait.py)", f"{YT}z8GxN8DoJbw&t=61"),
    "pov_stab": ("Our rotation tracking of 4 windows with in-camera stabilisation: head strap and chest mount", f"{YT}RALsdzdTe8Q"),
    "pov_land": ("Our integration of camera rotation around four landings (landing.py)", f"{YT}LUjR7gWmBvY"),
    "pov_LUjR": ("Frame reading at 60 fps, POV, Sergio iafrate", f"{YT}LUjR7gWmBvY"),
    "pov_z8Gx": ("Frame reading at 60 fps, mouth mount, Brad Campbell", f"{YT}z8GxN8DoJbw"),
    "pov_dtQ5": ("Frame reading at 60 fps, POV, Sergio iafrate", f"{YT}dtQ5OgTJLNk"),
    "pov_vis": ("Our count of frames with a hand or shoe in view during steady running, 94 sampled frames, 2 clips", f"{YT}6ojPzimBnhw&t=153"),
    "side": ("Frame reading of London Parkour side views, 240 fps capture confirmed by free fall (gravity.py: 209, 235, 245), one practitioner at demonstration pace", "https://www.youtube.com/@londonparkour"),
    "side_drop": ("Frame reading, Fight or Flight Academy, 8 foot drop to roll, about 240 fps by free fall (234 to 282)", f"{YT}9bRxMx-hmV0"),
    "side_lache": ("Frame reading, Hollywood Freerunner. Capture rate unknown, so only ratios are used", f"{YT}S4C2pWOoZrk"),
    "game_cam": ("Our rotation tracking of game footage. The game's field of view is assumed, so angles are good to about 20 %", f"{YT}48OzyRuIpPw"),
    "model": ("Spring-mass step model: half-sine ground force over the cited contact time (standard.py)", ""),
    "judge": ("Judgement of the author of this file. Test it with players", ""),
}


def m(typ, lo, hi, unit, src, kind, conf, note=""):
    return dict(typical=typ, min=lo, max=hi, unit=unit, source=src, kind=kind, confidence=conf, note=note)


ENVELOPE = {
    "top_speed_flat": m(8.0, 7.0, 9.0, "m/s", "judge", "estimated", "medium", "fit, skilled, not a sprinter. The cited sprint data reaches 8.99"),
    "sprint_time_constant": m(1.2, 1.1, 1.35, "s", "tau", "cited", "medium", "v = vmax (1 - exp(-t/tau)); cited 1.18 +- 0.07. 90 % of top speed after 2.3 tau = 2.7 s"),
    "standing_long_jump": m(2.83, 2.6, 3.1, "m", "grospretre2016", "cited", "high", "mean of 15 traceurs is 2.827; the range is our estimate"),
    "jump_height_with_arms": m(0.59, 0.5, 0.7, "m", "grospretre2016", "cited", "high", "mean 0.592; range estimated"),
    "running_jump_level_gap": m(4.5, 3.5, 5.5, "m", "judge", "estimated", "low", "ballistics at 7 m/s and 3.1 m/s up gives 4.4 m of flight, plus reach. No traceur data found"),
    "running_jump_takeoff_contact": m(120, 110, 220, "ms", "iaaf2017", "cited", "medium", "110 to 130 ms at competition speed; we measured 217 ms at jogging pace"),
    "penultimate_step_change": m(6, 0, 12, "%", "iaaf2017", "cited", "medium", "longer than the step before; track long jumpers"),
    "last_step_change": m(-9, -19, 0, "%", "iaaf2017", "cited", "medium", "shorter than the penultimate; track long jumpers"),
    "body_lowering_before_jump": m(9, 5, 12, "cm", "nsa2010", "cited", "medium", "mostly during the penultimate flight; range estimated"),
    "wall_run_height_record": m(4.0, 3.85, 4.0, "m", "gwr_wall", "cited", "medium", "smooth flat wall, 2009. Not a normal move"),
    "wall_run_practical_ledge": m(3.0, 2.6, 3.5, "m", "judge", "estimated", "medium", "ledge a skilled traceur catches with one foot on the wall. 3 m is the wall in the Croft study photo"),
    "wall_run_foot_gain": m(0.73, 0.51, 0.95, "m", "lawson2015", "cited", "high", "extra height of the centre of mass from one wall contact, +- 1 SD"),
    "wall_run_foot_contact": m(370, 290, 450, "ms", "lawson2015", "cited", "high", "single contact"),
    "wall_run_best_approach": m(3.0, 2.5, 4.0, "m/s", "croft2019", "cited", "medium", "least total leg work. Sprinting at a wall wastes energy; range estimated"),
    "wall_run_along_record": m(3.49, 0, 3.49, "m", "gwr_wallh", "cited", "medium", "horizontal distance along a wall, 2012. Mirror's Edge allows about 8 m (1.2 s at 7 m/s)"),
    "lache_record": m(5.56, 0, 5.56, "m", "gwr_lache", "cited", "medium", "bar to bar"),
    "lache_practical": m(2.5, 1.5, 3.5, "m", "judge", "estimated", "low", "no distribution of normal distances found"),
    "lache_to_wall_record": m(4.9, 0, 4.9, "m", "gwr_lachecat", "cited", "medium"),
    "drop_two_feet_lab": m(2.3, 1.7, 2.3, "m", "croft2017", "cited", "high", "highest box tested. Not everyone rolled, one of eleven refused above 1.7 m"),
    "drop_roll_seen": m(2.5, 2.2, 2.9, "m", "pov_LUjR", "derived", "medium", "0.95 s from push-off to contact at 47.5 s in the clip, assumed 2 m/s up"),
    "drop_reported_extreme": m(6.1, 0, 6.1, "m", "croft2017", "cited", "low", "hearsay quoted in the paper"),
    "slide_entry_speed": m(6.4, 5.8, 7.0, "m/s", "hanson2015", "cited", "high", "peak speed before the slide, +- 1 SD"),
}

LANDING = {
    "force_precision_0.75m": m(3.2, 2.7, 3.7, "body weights", "puddle2013", "cited", "high", "peak after 77 ms"),
    "force_roll_0.75m": m(2.9, 2.7, 3.1, "body weights", "puddle2013", "cited", "high", "peak after 80 ms; not significantly lower than precision"),
    "force_heel_landing_0.75m": m(5.2, 4.0, 6.4, "body weights", "puddle2013", "cited", "high", "peak after 44 ms"),
    "force_traceur_0.45m": m(2.5, 2.3, 2.7, "body weights", "standing2015", "cited", "high", "25 % of body height, peak after 91 ms"),
    "force_traceur_0.89m": m(3.6, 3.2, 4.0, "body weights", "standing2015", "cited", "high", "50 % of body height, peak after 56 ms"),
    "head_drop": m(32, 23, 40, "cm", "side", "measured", "medium", "after touchdown: precision 32, kong 40, pop vault 23. Knee angle was not measurable"),
    "head_lowest_after": m(230, 200, 270, "ms", "side", "measured", "medium", "from touchdown"),
    "head_half_recovered_after": m(430, 270, 500, "ms", "side", "measured", "medium", "from touchdown. Holding a stick takes longer"),
    "camera_kick_up": m(6, 4, 8, "deg", "pov_land", "measured", "medium", "nose up, 70 to 270 ms after touchdown, in three of three landings without a prior look-up"),
    "camera_dip_down": m(-12, -28, 0, "deg", "pov_land", "measured", "low", "below the pitch at contact, 230 to 370 ms after touchdown, clear in one of three (-25), -2 or none in the others"),
    "camera_back_to_run_gaze": m(800, 550, 1000, "ms", "pov_land", "measured", "low", "after a drop with hands down"),
    "camera_peak_pitch_rate": m(320, 170, 410, "deg/s", "pov_land", "measured", "medium"),
}

HEAD = {
    "cadence_running": m(2.94, 2.6, 3.4, "steps/s", "pov_rot", "measured", "high"),
    "pitch_per_step_raw": m(2.7, 1.6, 5.4, "deg peak to peak", "pov_rot", "measured", "medium", "quartiles 2.3 and 3.5. Windows were chosen for a clear rhythm, so this may read high. Treadmill study: 27 deg/s peak at 2.4 m/s, about 3.4 deg"),
    "pitch_per_stride_raw": m(1.9, 0.3, 3.5, "deg peak to peak", "pov_rot", "measured", "medium", "left and right steps differ. Never make them equal"),
    "pan_per_stride_raw": m(3.5, 0.7, 10.9, "deg peak to peak", "pov_rot", "measured", "medium", "includes steering in some windows"),
    "roll_per_stride_raw": m(2.2, 0.6, 10.4, "deg peak to peak", "pov_rot", "measured", "medium"),
    "pitch_second_harmonic_raw": m(0.32, 0.16, 0.66, "deg peak to peak", "pov_rot", "measured", "medium", "foot strike sharpness"),
    "pitch_rate_rms_raw": m(33, 21, 72, "deg/s", "pov_rot", "measured", "medium"),
    "pan_rate_rms_raw": m(39, 12, 73, "deg/s", "pov_rot", "measured", "medium"),
    "roll_rate_rms_raw": m(27, 17, 82, "deg/s", "pov_rot", "measured", "medium"),
    "pitch_power_share_2.2_4.8Hz": m(0.63, 0.45, 0.88, "of 0.2 to 10 Hz", "pov_rot", "measured", "medium", "step band"),
    "pan_power_share_1_2.2Hz": m(0.32, 0.09, 0.60, "of 0.2 to 10 Hz", "pov_rot", "measured", "medium", "stride band"),
    "roll_power_share_1_2.2Hz": m(0.20, 0.01, 0.53, "of 0.2 to 10 Hz", "pov_rot", "measured", "medium", "stride band"),
    "pitch_per_step_stabilised": m(0.4, 0.16, 0.5, "deg peak to peak", "pov_stab", "measured", "medium", "in-camera stabilisation removes about 85 %"),
    "pan_per_stride_stabilised": m(0.33, 0.30, 0.44, "deg peak to peak", "pov_stab", "measured", "medium"),
    "roll_per_stride_stabilised": m(1.1, 0.13, 2.2, "deg peak to peak", "pov_stab", "measured", "low", "2 on the head strap, 0.2 on the chest mount"),
    "bob_at_4.7": m(5.7, 5.0, 7.0, "cm peak to peak", "pov_ground", "measured", "medium", "one window. The model gives 7.1 for the centre of mass"),
    "bob_peak_literature": m(10, 8, 10, "cm peak to peak", "cavagna2008", "cited", "high", "centre of mass at about 10 km/h, young adults. It falls at higher speeds"),
    "sway_at_4.7": m(6.9, 4, 10, "cm peak to peak", "pov_ground", "measured", "low", "one window, side to side per stride; range estimated"),
    "pitch_phase": m(-5, -30, 30, "deg of step", "pov_ground", "measured", "low", "nose is highest when the head is lowest, so the aim point holds still. Two of five windows at 355 and 356 deg, three slow or walking windows scatter. Agrees with crane1997"),
    "head_angle_limit": m(20, 0, 20, "deg", "pozzo1990", "cited", "medium", "pitch range of the skull over walking, running in place and hopping"),
    "hand_in_view_running": m(22, 18, 26, "% of frames", "pov_vis", "measured", "medium", "fingers or fist at the lower edge, 100 to 200 ms per swing, rarely both together"),
    "shoe_in_view_running": m(5, 0, 8, "% of frames", "pov_vis", "measured", "low", "only when looking down more than about 30 deg"),
}

PROFILES = {
    "authentic": dict(gain_pitch=1.0, gain_pan=0.7, gain_roll=0.8, gain_height=1.0, landing_gain=1.0, kind="estimated", source="judge",
                      note="Raw amplitudes. Pan is reduced because the measured value contains steering"),
    "comfortable": dict(gain_pitch=0.30, gain_pan=0.20, gain_roll=0.35, gain_height=0.6, landing_gain=0.5, kind="estimated", source="judge",
                        note="Recommended default. Between raw and in-camera stabilised, which is what most viewers know as action-camera footage"),
    "motion_safe": dict(gain_pitch=0.0, gain_pan=0.0, gain_roll=0.0, gain_height=0.0, landing_gain=0.0, kind="estimated", source="xag117",
                        note="Shake and bob must be fully removable. Keep a landing dip of the eye position only, at most 6 cm, eased, no rotation. The horizon stays level in rolls: cut or fade instead of tumbling"),
}

A, B = "240 fps side view, demonstration pace", "60 fps POV, at speed"
VERBS = {
    "speed_vault": dict(zero="hand touches", takes=[
        (A, "side", "medium", [(-238, "take-off foot down"), (0, "hand down, body still behind the wall"), (29, "take-off foot leaves"), (533, "hand leaves, now behind the hip"), (567, "first foot down"), (812, "second foot down")]),
        (B + ", low side vault", "pov_LUjR", "medium", [(0, "right hand down on the far part of the ledge"), (400, "hand leaves")])],
        head="Stays level, passes over the hand, torso leans 20 to 40 deg to the hand side", eyes="Ledge until the hand is down, then the exit",
        sees="One forearm from the lower corner on the hand side, open palm on the ledge, thumb side toward the centre. Knees and shoes sweep the lower half to the other side for 200 to 300 ms. The palm slides out of the bottom edge before it leaves the ledge.",
        speed="Nearly kept. At 5 m/s the hand can stay down only about 240 ms, since the arm covers about 1.2 m (derived)"),
    "lazy_vault": dict(zero="take-off foot leaves", takes=[
        (A, "side", "low", [(-350, "near hand is already on the wall"), (517, "first foot down"), (660, "hand leaves"), (838, "second foot down")])],
        head="Torso leans back and away from the wall, face turns along the direction of travel", eyes="Hand, then landing",
        sees="Near hand low at the side edge, both legs rising across the frame one after the other. The free arm swings high and leaves the view.",
        speed="Loses speed. Used at an angle to the wall and at walking or jogging pace"),
    "kong": dict(zero="both hands touch", takes=[
        (A + ", from standing", "side", "medium", [(113, "feet leave the ground"), (383, "hands leave, beside the hips"), (758, "feet down"), (990, "head lowest")]),
        (B + ", double kong over a table", "pov_z8Gx", "medium", [(-235, "take-off foot leaves"), (0, "first hand contact"), (130, "hands leave"), (233, "second hand contact"), (500, "hands leave"), (868, "feet down")]),
        (B + ", kong to a foot on the table", "pov_z8Gx", "medium", [(0, "hands down"), (300, "hands leave"), (330, "foot down on the table")])],
        head="Leads. Drops toward hand height, then rises as the hands push", eyes="Hands' target until contact, exit from the moment the hands push",
        sees="Both arms enter from the lower corners, reach the middle of the frame, palms flat, fingers spread, a shoulder width apart. The surface fills the view for about 200 ms. Hands run out of the bottom edge. Feet are not seen until they appear at the bottom just before landing.",
        speed="Horizontal speed kept, landing is the hardest of the vaults"),
    "dash_vault": dict(zero="both hands touch", takes=[
        (A, "side", "medium", [(-275, "take-off foot leaves"), (0, "hands down, behind the hips, legs already over"), (333, "hands leave"), (413, "both feet down"), (617, "head lowest")])],
        head="Upright or leaning back", eyes="Over the shoes to the landing",
        sees="Both legs straight out in front, shoes in the middle of the frame. Hands out of view, or only at the lower edges.",
        speed="Kept or slightly raised by the push. Softest landing of the vaults"),
    "safety_vault": dict(zero="hand touches", takes=[
        (A, "side", "medium", [(33, "take-off foot leaves"), (758, "hand leaves"), (767, "first foot down")])],
        head="Low and forward over the support hand", eyes="Hand and foot placement, then landing",
        sees="One straight arm down the side, the opposite foot on the ledge near the centre, the other knee passing between them.",
        speed="Loses the most speed, never loses contact"),
    "arm_jump": dict(zero="hands touch the ledge", takes=[
        (A + ", from standing", "side", "medium", [(-429, "feet leave"), (-54, "feet touch the wall"), (0, "hands on the ledge"), (163, "lowest point of the hang")]),
        (B, "pov_LUjR", "medium", [(-400, "take-off foot leaves"), (-50, "feet touch the wall"), (0, "hands on the ledge"), (100, "wall fills the view")])],
        head="Swings toward the wall and stops a forearm's length away", eyes="Ledge all the way, then the wall",
        sees="Both hands reach from the upper half of the frame and close on the ledge near the horizon line. Shoes appear at the bottom centre just before the wall. After contact the head sinks, the ledge and fingers leave through the top edge and wall texture fills the frame.",
        speed="Goes to zero through legs first, arms second"),
    "climb_up": dict(zero="start of the pull", takes=[
        ("30 fps side view, real time", "side", "medium", [(0, "lowest point, arms straight"), (800, "chest over the ledge"), (1700, "arms straight, hips at the ledge")]),
        (B + ", directly after an arm jump", "pov_LUjR", "high", [(0, "hands on the ledge, arm jump lands"), (700, "ledge crosses the view"), (770, "eyes above the ledge")]),
        (B + ", second take", "pov_LUjR", "high", [(0, "hands on the ledge"), (850, "ledge crosses the view"), (920, "eyes above the ledge")])],
        head="Forward over the hands as the elbows turn over", eyes="Wall, then the ground beyond the ledge",
        sees="Wall texture sliding down, then the edge sweeps from top to bottom of the frame in 100 to 150 ms with strong blur, then the top surface a hand's width from the lens. Hands reappear at the lower corners, palms down, pressing.",
        speed="Stops. Whole move 1.5 to 2 s to standing for a good climber (estimated)"),
    "tic_tac": dict(zero="foot touches the wall", takes=[
        (A, "side", "low", [(-60, "take-off foot leaves the ground"), (200, "foot leaves the wall"), (500, "foot down on the other side")]),
        (B + ", push off a pillar", "pov_LUjR", "medium", [(0, "foot on the pillar"), (250, "foot leaves"), (850, "feet down, lower level")])],
        head="Leans away from the wall by 15 to 30 deg (estimated), turns to the exit during contact", eyes="Foot placement until 100 ms before contact, then the target",
        sees="One shoe climbs from the bottom edge to the lower third against the wall, knee bent. Then the wall slides out on that side and both knees show in flight.",
        speed="Turns speed sideways and up. One contact, not a run along the wall"),
    "wall_climb": dict(zero="foot touches the wall", takes=[
        (A, "side", "medium", [(0, "foot on the wall at hip height, other foot leaves the ground within 60 ms"), (320, "leading hand reaches the ledge"), (400, "foot leaves the wall"), (640, "settled in a hang")])],
        head="Moves up, face stays a forearm from the wall", eyes="The ledge the whole time, looking up 30 to 60 deg",
        sees="Arms up out of the top edge or framing it, wall texture falling fast, one knee at the bottom edge.",
        speed="Approach about 3 m/s is best. Faster gives no more height"),
    "pop_vault": dict(zero="foot touches the wall", takes=[
        (A, "side", "medium", [(58, "other foot leaves the ground"), (83, "hands on top"), (280, "foot leaves the wall"), (675, "hands leave"), (1208, "feet down")]),
        (B, "pov_LUjR", "medium", [(0, "foot on the wall"), (120, "foot leaves"), (133, "hands on top"), (330, "head past the far edge, hands at the bottom of the frame")])],
        head="Rises over the wall, then drops forward", eyes="Top edge, then beyond it",
        sees="A shoe on the wall at the bottom centre, both arms over the top edge, the coping passes below the lens, both palms at the lower edge.",
        speed="Horizontal speed mostly lost at the foot plant, regained as height"),
    "drop_roll": dict(zero="feet touch", takes=[
        (B + ", about 2.5 m", "pov_LUjR", "high", [(-950, "feet leave the ledge"), (70, "hands enter the view, reaching to one side"), (150, "hands on the ground"), (270, "view passes the ground, sky appears"), (330, "upside down, own legs against the sky"), (530, "sky leaves the view"), (600, "hand on the ground behind, pushing"), (1000, "hand leaves"), (1270, "eyes level, running on")]),
        (A + ", 8 foot drop", "side_drop", "low", [(0, "feet touch"), (480, "hands on the ground"), (950, "shoulder on the ground"), (1650, "foot down again"), (2200, "standing")])],
        head="Tucked to one side. Never touches", eyes="Landing spot until contact, then nothing useful, then forward",
        sees="Straight down between two shoes. Hands come together from both lower corners. Ground rushes in, a blurred sweep, sky with both knees and a red shoe across it, ground again with one flat hand, horizon.",
        speed="Forward speed kept, usually with a turn of 20 to 40 deg off the line (estimated)"),
    "drop_hands": dict(zero="feet touch", takes=[
        (B + ", about 2 m, no roll", "pov_LUjR", "medium", [(170, "hands on the ground"), (350, "hands leave"), (900, "running gaze, next step")]),
        (B + ", second take", "pov_LUjR", "medium", [(210, "hands on the ground"), (350, "hands leave"), (600, "first step out")])],
        head="Falls 30 to 40 cm below its height at contact", eyes="Landing spot, then the exit",
        sees="Shoes at the bottom centre, both palms slap down in the middle of the frame, then slide out at the bottom.",
        speed="About half is lost (estimated)"),
    "precision": dict(zero="feet touch", takes=[
        (A + ", standing jump", "side", "high", [(-690, "deepest crouch, arms back"), (-400, "feet leave, arms forward and up"), (270, "deepest absorption"), (500, "half way up"), (760, "standing height")]),
        (A + ", running jump", "side", "medium", [(-734, "take-off foot down"), (-517, "take-off foot leaves"), (190, "deepest absorption")])],
        head="Forward of the feet in flight, over them at the stick", eyes="Fixed on the landing edge from before take-off until contact",
        sees="Arms swing up through the frame at take-off and leave through the top. In flight two knees rise, then two shoes come up into the lower third and cover the target. Arms come back wide at both edges for balance.",
        speed="Zero in a stick. A run-through step removes the hold"),
    "slide": dict(zero="hip or leg touches the ground", takes=[
        ("cited, planned baseball slide", "hanson2015", "high", [(-270, "starts folding a leg"), (-160, "airborne, skimming"), (0, "down"), (570, "reaches the base after 570 ms")]),
        ("cited, late decision", "hanson2015", "high", [(-340, "starts folding a leg"), (-100, "airborne"), (0, "down"), (220, "reaches the base after 220 ms")])],
        head="Falls about 0.9 m in 250 ms and leans back (estimated)", eyes="The gap and the space behind it",
        sees="One leg straight ahead along the centre line, sole up, the other folded. One hand trails at a lower corner. No parkour POV take was found, so this view is estimated.",
        speed="Clothing on concrete or roofing brakes at 4 to 6 m/s2 (estimated). From 6.4 m/s that is 3.4 to 5 m to a stop. A dry roof does not slide like a game floor"),
    "underbar": dict(zero="hands catch the bar", takes=[
        (A, "side", "low", [(750, "hands release"), (1000, "first foot down")])],
        head="Passes under last, leaning back, face up", eyes="Bar until the catch, then between the shoes",
        sees="Both hands on the bar at the top of the frame, both legs shooting forward through the gap, then the bar passes overhead very close.",
        speed="Mostly kept if the feet lead"),
    "lache": dict(zero="release", takes=[],
        head="Behind the hands, then thrown up and forward", eyes="Target from the bottom of the swing on",
        sees="Hands on the bar at the top edge, body and legs swinging up into the lower half before release, hands leaving through the top edge.",
        speed="No absolute times: the only side view has an unknown capture rate. In it, bottom of swing to release lasted 1.7 times as long as the flight (measured, low confidence). Simulate a pendulum instead of using a clock"),
    "balance_walk": dict(zero="n/a", takes=[],
        head="Quiet, level, small corrections at the hips and arms", eyes="Along the rail. Guides disagree between the far end and half a metre ahead",
        sees="Rail as a line up the centre, each shoe entering at the bottom edge and landing on it, both arms at the side edges, moving in opposition.",
        speed="Gap: nothing measured. Mirror's Edge uses 2.45 m/s at most"),
    "dismount": dict(zero="feet leave the ledge", takes=[
        (B + ", push off a ledge", "pov_LUjR", "medium", [(0, "pushes away from the ledge"), (800, "feet touch"), (970, "hands on the ground")])],
        head="Looks down past the knees the whole way", eyes="Landing spot",
        sees="Knees together at the bottom edge, shoes appear below them in the last 300 ms, wall sliding up at one side.",
        speed="Falls freely. Never slow the fall for readability"),
}

GAMES = {
    "me_top_speed": m(7.2, 7.2, 7.2, "m/s", "faith", "cited", "medium", "Mirror's Edge 2008"),
    "me_time_to_4": m(0.4, 0.4, 0.4, "s", "faith", "cited", "medium", "then 5.2 m/s at 1 s, 6.5 at 3.5 s, 7.2 at 7 s"),
    "me_gravity": m(16.4, 8.0, 16.4, "m/s2", "faith", "cited", "medium", "from a developer comment; the config file says 8.0 and the doubling is unexplained"),
    "me_jump_height": m(1.2, 1.2, 1.2, "m", "faith", "cited", "medium", "6.3 m/s up, 0.77 s in the air"),
    "me_air_control": m(1.5, 1.5, 1.5, "m/s2", "faith", "cited", "medium", "you commit to a jump"),
    "me_wallrun": m(1.2, 1.2, 1.2, "s", "faith", "cited", "medium", "half gravity, lifts 1.7 m"),
    "me_roll_window": m(0.2, 0.2, 0.2, "s", "faith", "cited", "medium", "press before landing; 0.6 s lockout stops mashing"),
    "me_hard_landing": m(5.3, 5.3, 5.3, "m", "faith", "cited", "medium", "1.8 s without control unless rolled; fatal at 10 m"),
    "me_pull_up": m(1.5, 1.5, 1.5, "s", "faith", "cited", "medium"),
    "me_slide_brake": m(1.3, 1.3, 1.3, "s", "faith", "cited", "medium", "from full sprint to 2.5 m/s, about 3.6 m/s2"),
    "celeste_coyote": m(100, 83, 100, "ms", "celeste", "cited", "high", "a 2D platformer, the best documented value"),
    "celeste_buffer": m(80, 80, 80, "ms", "celestebuf", "cited", "low"),
    "dl2_pitch_per_step": m(1.2, 1.1, 1.2, "deg peak to peak", "game_cam", "measured", "low", "at 4.1 to 4.2 steps/s, a cadence our real clips never reached"),
    "me_pitch_per_step": m(0.5, 0.3, 1.0, "deg peak to peak", "game_cam", "measured", "low", "Mirror's Edge and Catalyst, mostly pan and roll at 0.8 to 1 Hz from steering"),
}

# speed m/s: stride length m, contact time s
DORN = {3.49: (2.62, 0.243), 5.17: (3.42, 0.188), 6.96: (3.99, 0.145), 8.99: (4.10, 0.118)}
HEAD_SHARE = 5.7 / 7.1  # measured head bob over modelled centre of mass at 4.7 m/s


def harmonics(y: np.ndarray, n: int) -> list[tuple[float, float]]:
    """(cos, sin) coefficients of y sampled over one period, without the mean."""
    p = np.arange(len(y)) / len(y)
    return [(float(2 * np.mean(y * np.cos(2 * pi * k * p))), float(2 * np.mean(y * np.sin(2 * pi * k * p)))) for k in range(1, n + 1)]


def gait() -> list[dict]:
    rows = []
    for v, (stride, tc) in DORN.items():
        T = stride / 2 / v  # one step
        n = 4000
        t = (np.arange(n) / n - 0.5) * T  # mid-stance at t = 0
        F = np.where(np.abs(t) < tc / 2, pi / 2 * T / tc * np.cos(pi * t / tc), 0)
        a = 9.81 * (F - F.mean())
        vel = np.cumsum(a) * T / n
        y = np.cumsum(vel - vel.mean()) * T / n
        com = harmonics(np.roll(y - y.mean(), -n // 2), 3)
        # foot relative to the hip over a stride: linear sweep on the ground, cosine return in the air
        ts, s = np.arange(n) / n * 2 * T, v * tc
        foot = np.where(ts < tc, s / 2 - v * ts, -s / 2 * np.cos(pi * (ts - tc) / (2 * T - tc)))
        rows.append(dict(
            speed=v, cadence=round(1 / T, 2), step_length=round(stride / 2, 2), contact_ms=round(1000 * tc), flight_ms=round(1000 * (T - tc)),
            peak_force_bw=round(pi / 2 * T / tc, 2), com_height_pp_cm=round(100 * float(np.ptp(y)), 1),
            head_height_cos_cm=[round(100 * HEAD_SHARE * c, 2) for c, _ in com],
            foot_sweep_m=round(s, 2), foot_fore_aft_cos_sin_m=[[round(c, 3), round(q, 3)] for c, q in harmonics(foot, 3)]))
    return rows


CURVES = {
    "head_pitch_deg": dict(phase="step", cos=[1.35, 0.16], kind="measured", source="pov_rot", confidence="medium", note="nose up positive, raw median, not dependent on speed in our data (2 to 5 m/s). Phase is low confidence"),
    "head_pitch_left_right_deg": dict(phase="stride", cos=[0.95], kind="measured", source="pov_rot", confidence="medium", note="difference between left and right steps. Phase not measured"),
    "head_pan_deg": dict(phase="stride", sin=[1.75], kind="measured", source="pov_rot", confidence="low", note="phase not measured"),
    "head_roll_deg": dict(phase="stride", sin=[1.1], kind="measured", source="pov_rot", confidence="low", note="phase not measured. Tilting toward the stance foot is an estimate"),
    "head_sway_cm": dict(phase="stride", sin=[3.4], kind="measured", source="pov_ground", confidence="low", note="toward the stance foot, one window"),
    "pelvis_axial_deg": dict(phase="stride", cos=[8.0], kind="cited", source="nagahara2018", confidence="medium", note="16 deg range at sprint; about 11 at 2.7 m/s and 12 to 13 at 3.8 m/s (pelvisrun). Reading the quoted angle as a range is our interpretation"),
    "pelvis_obliquity_deg": dict(phase="stride", sin=[4.4], kind="cited", source="nagahara2018", confidence="low", note="8.8 deg early in the sprint, less later"),
    "thorax_axial_deg": dict(phase="stride", cos=[-11.75], kind="cited", source="nagahara2018", confidence="medium", note="23.5 deg range at sprint, opposite to the pelvis"),
    "shoulder_flexion_deg": dict(phase="stride", cos=[-35.0], kind="estimated", source="judge", confidence="low", note="70 deg range at a run, up to 100 at a sprint. Opposite to the same side's leg. No cited value found"),
    "elbow_flexion_deg": dict(phase="stride", offset=95.0, cos=[15.0], kind="estimated", source="judge", confidence="low", note="more open behind the body. No cited value found"),
}


def table(head: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def metrics(group: dict) -> str:
    return table(["Quantity", "Typical", "Range", "Unit", "Basis", "Conf.", "Source", "Note"],
                 [[f"`{k}`", d["typical"], f"{d['min']} to {d['max']}", d["unit"], d["kind"], d["confidence"], d["source"], d["note"]] for k, d in group.items()])


def verbs() -> str:
    out = []
    for name, v in VERBS.items():
        out.append(f"### {name.replace('_', ' ').capitalize()}\n")
        for take, src, conf, ev in v["takes"]:
            out.append(f"{take}. Zero: {v['zero']}. {'Cited' if src == 'hanson2015' else 'Measured'}, {conf} confidence, `{src}`.\n")
            ev = ev if any(t == 0 for t, _ in ev) else sorted(ev + [(0, v["zero"])])
            out.append(table(["ms", "Event"], [[t, e] for t, e in ev]) + "\n")
        out += [f"- **Head:** {v['head']}.", f"- **Eyes:** {v['eyes']}.", f"- **In view:** {v['sees']}", f"- **Speed:** {v['speed']}.\n"]
    return "\n".join(out)


def check() -> None:
    for g in (ENVELOPE, LANDING, HEAD, GAMES):
        for k, d in g.items():
            assert d["source"] in SOURCES, k
            assert d["min"] <= d["typical"] <= d["max"], k
            assert d["kind"] in ("measured", "cited", "derived", "estimated") and d["confidence"] in ("high", "medium", "low"), k
            assert (d["source"] == "judge") == (d["kind"] == "estimated"), k
    for k, v in VERBS.items():
        for _, src, _, ev in v["takes"]:
            assert src in SOURCES and [t for t, _ in ev] == sorted(t for t, _ in ev), k
    for c in CURVES.values():
        assert c["source"] in SOURCES


if __name__ == "__main__":
    check()
    g = gait()
    data = dict(
        note="Generated by tools/reference/motion/standard.py. Do not edit. Prose and method: motion-standard.md",
        conventions=dict(step_phase="0 at mid-stance, 1 step = 1 cycle", stride_phase="0 at right mid-stance, 1 stride = 2 steps",
                         evaluate="offset + sum over k of cos[k-1] cos(2 pi k phase) + sin[k-1] sin(2 pi k phase)", signs="pitch nose up, pan right, roll right ear down",
                         foot="fore-aft position relative to the hip, metres, phase 0 at touchdown of that foot, pairs are [cos, sin]"),
        sources={k: dict(text=t, url=u) for k, (t, u) in SOURCES.items()},
        envelope=ENVELOPE, landing=LANDING, head=HEAD,
        gait=dict(by_speed=g, kind="derived", source=["dorn2012", "model", "pov_ground"], confidence="medium", curves=CURVES),
        camera_profiles=PROFILES,
        verbs={k: {**{q: v[q] for q in ("zero", "head", "eyes", "sees", "speed")},
                   "takes": [dict(footage=t, source=s, kind="cited" if s == "hanson2015" else "measured", confidence=c, events=[dict(ms=ms, event=e) for ms, e in ev]) for t, s, c, ev in v["takes"]]} for k, v in VERBS.items()},
        games=GAMES)
    parts = dict(
        envelope=metrics(ENVELOPE), landing=metrics(LANDING), head=metrics(HEAD), games=metrics(GAMES), verbs=verbs(),
        gait=table(["Speed m/s", "Steps/s", "Step m", "Contact ms", "Flight ms", "Peak force BW", "Centre of mass cm", "Head height cos 1, 2, 3 cm", "Foot sweep m", "Foot fore-aft [cos, sin] 1, 2, 3 m"],
                   [[r["speed"], r["cadence"], r["step_length"], r["contact_ms"], r["flight_ms"], r["peak_force_bw"], r["com_height_pp_cm"], ", ".join(map(str, r["head_height_cos_cm"])), r["foot_sweep_m"], " ".join(map(str, r["foot_fore_aft_cos_sin_m"]))] for r in g]),
        curves=table(["Curve", "Phase", "Offset", "cos", "sin", "Basis", "Conf.", "Source", "Note"],
                     [[f"`{k}`", c["phase"], c.get("offset", 0), c.get("cos", ""), c.get("sin", ""), c["kind"], c["confidence"], c["source"], c["note"]] for k, c in CURVES.items()]),
        profiles=table(["Profile", "Pitch", "Pan", "Roll", "Height", "Landing", "Basis", "Note"],
                       [[k, p["gain_pitch"], p["gain_pan"], p["gain_roll"], p["gain_height"], p["landing_gain"], p["kind"], p["note"]] for k, p in PROFILES.items()]),
        sources="\n".join(f"- `{k}`: {t}." + (f" <{u}>" if u else "") for k, (t, u) in SOURCES.items()))
    text = re.sub(r"\{\{(\w+)\}\}", lambda x: parts.pop(x[1]), (HERE / "standard.tmpl.md").read_text())
    assert not parts, f"template does not use {list(parts)}"
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "motion-standard.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    (DOCS / "motion-standard.md").write_text(text)
    for r in g:
        print(r)
