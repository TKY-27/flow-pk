# G2 critique, round 1

**Overall: REJECT.** Against the bar "on par with existing parkour games and videos", vaults and the roll are there. Walls, hangs, hard landings and collisions are not. Five S1.

Subject: commit `5e19a4d`, frozen copy, Chrome, default settings (light assistance, comfortable head) unless named. Judged before reading the team's results.

| G2 line | Verdict | Evidence |
|---|---|---|
| Every verb on arbitrary geometry | **REJECT** | G2-1, G2-2 on the real roofs |
| Position never jumps, no tunnelling | PASS for the body | 0 violations in 10,020 s of new random yards, 0 in 4,062 s on real roofs. The camera does jump: G2-5 |
| No stuck state over 1 s | **REJECT** | G2-2. The shipped fuzz reports after 4 s and leaves out hangs, swings and ladders |
| Same result at 30 to 144 Hz | PASS | `determinism.test.ts` |
| Feet and hands within 2 cm | **REJECT** | G2-3. Drawn hands were off by over 2 cm in 6 of 61 holds, worst 21.7; drawn feet slid 5.5 cm at worst |
| Head motion and timing in the measured ranges | **REJECT** | Running passes: 2.7° per step, 2.9 steps/s at 4.2 m/s, nose up when the head is low. A 0.75 m drop passes. A 1.5 m drop does not: the head falls 89 cm (footage 30 to 40), is half back after 750 ms (270 to 500), and there is no nose kick |

## Critical defects

Positions are feet, x, y, z; yaw in radians; W and Shift held.

**G2-1, S1. Jump in front of a wall is often lost.** One tap 0.6 to 2.2 m before real walls of 1.7 to 2.6 m, aim held still: 83 of 150 runners were not over within 3 s, and 73 of 150 when jump was held for 1 s. Some of these end in G2-2. At 0.9 to 1.6 m only 6 of 150 failed.
Repro: 430.80, 24.00, -299.91, yaw 4.649, tap jump for 0.12 s at 1.30 s. The controller picks "mantle (later), wall-climb (later)", does neither, and the runner hits the shed at 2.22 s. A tap 0.05 s later climbs. `g2-1-ignored-press.jpg`. Better: a press near a wall always starts the climb, at worst a clumsy one.

**G2-2, S1. The hands take edges the body cannot leave upwards.** Thrown at real roof edges, then W and three taps of jump in 3 s: 91 of 355 were still hanging. No move, no sign why.
Repro: 434.65, 24.00, -300.36, yaw 4.811, tap at 1.20 s: hangs from the shed roof for good. Also the cornice below a parapet at 427.18, 24.00, -285.56, reached from the west: `g2-1-cornice.jpg`. Likely cause there: `overLedge` in `climb.ts` returns without a reason under 1.05 m of headroom. Better: climb onto the lip, reach on to the parapet, or do not grab.

**G2-3, S1. A hard landing is a skid on flat palms.** From 2.4 m at 7.8 m/s the left palm stays down for 0.78 s and slides 3.1 m, the body stops dead and runs again after 1.23 s. From 2.2 m it costs 0.33 s, so there is a cliff. In the footage both palms stay planted for 130 to 200 ms, the body passes over them and runs on.
Repro: 435.2, 26.5, -286.4, yaw 3.1416, no other key, 3.8 s. `g2-1-landing.jpg`, aligned at the feet.

**G2-4, S1. Running into something has no weight.** A sprint into a 1.05 m wall ends from 4.7 to 0 m/s in one tick, 57 g. No hand comes up, the head moves on 5 cm, the pitch stays within 1°. Then the picture stands still.
Repro: 430, 24, -289.5, yaw -1.5708, tap jump at 1.7 s in the open, then run on into the parapet. Better: hands on the wall, a fold of the chest, a step back.

**G2-5, S1. The camera jumps, and ends up in the runner's own shirt.** With erratic input on real roofs the camera moved over 5 cm further in one tick than the body's speed allows 9.2 times per 10 minutes, median 8 cm, worst 34 cm: rolls, hard landings, mantles, lowering.
Repro: `g2-1-camera-jump.json`: 337 ticks of [moveX, moveY, yaw, pitch, sprint, jump, crouch] from its `start`. At tick 276 the view drops into the shirt, which then fills most of the picture: `g2-1-camera-in-shirt.jpg`.

**Minor, one line:** "motion safe" keeps 5.7 of 8.2 cm of bob while its test checks only the angle; the glance pulls the aim down by up to 25° for about 1 s per dash vault; after a wall run the arm stays bent on empty air for 0.5 s; the slap event repeats every second tick, up to 54 times in one landing (`down.ts`); no knees or shoes in drops (AN-5); the horizon never tilts; from a standstill 2.5 m is out of reach; holding jump the whole way is as fast as the best tap, so timing earns nothing by default.

## Keep

Vault timing (hand down 180 to 370 ms on walls up to 1.1 m, speed kept), the roll (level again after 1.2 s, footage 1.27), first visible reaction to a key after 17 to 42 ms in the median, stopping at an edge, step rhythm and nod, the body's shadow.

## Three changes with the greatest effect

1. A press near a wall and a hang always lead somewhere (G2-1, G2-2).
2. Contacts with weight: planted palms, hands on walls, speed lost gradually (G2-3, G2-4).
3. One camera path that cannot jump or enter the body (G2-5).

## Not done

Testing was stopped by the producer. Played by hand: about 3.5 minutes, not ten, plus 84 s along a scripted route. Clips of Mirror's Edge and Ghostrunner were not compared; nobody tested comfort on people. In a blind test of 16 half-second strips I named all 16 correctly, but I knew the places by then. What gave the game away apart from the place: a level horizon, no legs in flight, palms fixed in the picture.
