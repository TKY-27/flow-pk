# FlowPK: script

Owner: narrative and voice. The dialogue itself lives in `docs/story/lines/*.txt` and nowhere else; the build turns it into
`src/game/story/lines.json`. This file holds what a line list cannot: who these people are, the shots, and the rules.
World names, signs and found papers are in `src/game/story/world.json`.

## The story in one paragraph

On a bright Tuesday the Interior Directorate switches off Alvar's telephones for "maintenance" and starts collecting the
4,112 people on a list. The paper copy has been burned. A records clerk walks out with the film. A retired building
inspector who knows every roof in the city talks them east, towards a rescue pilot who owes her an apology. The Directorate
politely closes the hospital. She sends them south to a roof she once tested because it was a roof. Then the people on her
stairs reach her door, and she stops talking. The helicopter lifts. A courteous voice asks, for the record, how many are on
board, and the pilot tells him.

The arithmetic is never explained. 4,112 on the film, one pilot, one passenger: **"Four thousand, one hundred and
fourteen."** After it, two clicks on the handler's channel. That sound was the runner's word for yes in the first minute. She
is alive, and she cannot speak.

## Four objects that carry it

Each is planted as something practical and comes back changed. None is ever commented on.

| Object | First | Then | Last |
|--------|-------|------|------|
| The number | "4,112 names. Keep it dry." | 84 coaches, 49 seats, four spare (transport memo) | 4,114 on board |
| Two clicks | "They keep voices. Two clicks for yes." | the handler asks for them after a bad landing, or a death | the last sound of the game is hers |
| The coat | loudspeaker: "...your identity card ready. And a coat." | "The man downstairs asked if he needed a coat. They said yes." | a kitchen note: "I took the brown coat, they said to." |
| Roofs she signed for | "Every stair in this city goes to the roof. I made sure of it." | the hangar she closed; "Four tonnes. I tested it." | the load-test certificate, "Because it is a roof." |

A fifth is for players who read paper. She asks not to be told whether she is on the list. Census sheet 31 answers it:
entry 0388, 14 Rua das Amoras, **third** floor left. The controller says the fourth.

## Voices on the page

| Voice | Who | Syntax | Never |
|-------|-----|--------|-------|
| Handler, Marta Vidal, 68 | building inspector, retired | no subjects, nouns first, storeys, metres, materials | "run", "hurry", praise beyond two words, a question she does not need answered |
| Pilot, 55 | flies rescue; no name given | verb first, then wind, fuel, time; contractions | volume, bravado |
| Controller, Deputy Director Sampaio, 52 | has read every file | whole sentences, no contractions, thanks, regrets, permission | sarcasm, threats, the word "arrest" |
| Dispatcher | on the net all day | place, direction, number | opinion (except once: "Leave it some water.") |
| Warden 1, near retirement | decent, slow | "please", "come on" | jumping |
| Warden 2 | by the book | imperatives, reports | doubt |
| Warden 3, young | talks when nervous | says things twice | calm |
| Interceptors 1 and 2 | runners | three words, on the breath | a finished sentence |
| Marksman, Kestrel pilot | technicians | state, reason | emotion |
| The runner | eleven years in Records | two clicks, breath | speech |

## What was taken from other writers (technique, not lines)

- **Start small and specific.** Tony Gilroy, BAFTA Screenwriters' Lecture, 2013: big themes drown a script; a small exact thing
  gives access to something larger. So the state here is coaches, a coat and a drawer that sticks.
- **Cut the line that explains the beat.** In the same lecture he picks out an unnecessary "let me do the math" line in his
  own film. The coach line gives 84 and 49 and stops. The player multiplies.
- **Procedure is the suspense engine.** *United 93* gets tension from layered professional talk. Radio procedure exists to
  keep things calm, so the smallest departure is loud: "Laser. Laser on my glass." The handler says "please" once, to a dead line.
- **Let the listener build the unseen room.** *The Guilty* (Möller) works from what a call lets you hear. We never see the
  handler's flat; we get "the man downstairs", then "third".
- **Official language removes the agent.** Orwell and Klemperer on phrases that spread by habit. Sampaio's sentences have no
  one doing anything: residents "will be offered transport".
- **Silence is the default; every bark needs a true reason.** Elan Ruskin's Left 4 Dead talk (GDC 2012): lines match criteria,
  nothing matched means nothing said, and memory prevents repeats. Our `needs` keys are those criteria.

Sources: static.bafta.org (Gilroy transcript), media.gdcvault.com (Ruskin slides), nofilmschool.com and Los Angeles Times on
*The Guilty*, sightlines.media and salon.com on *United 93*, orwellfoundation.com, bookinlight.com on Klemperer.

## Intro, about 66 seconds

Real city, real time of day, engine camera. One continuous sound world: no music until the hand-over, only wind, a flag line,
distant engines and the loudspeakers' slap-back. Lines are `intro.01` to `intro.12`; waits are in `00-scenes.txt`.
Lens: 35 mm equivalent until shot 6, then the game's own field of view, so the change to first person is a change of
purpose, not of picture.

| # | Time | Picture | Sound and line |
|---|------|---------|----------------|
| 1 | 0:00 | Black. Then a limewashed wall filling the frame, sun on it, a drying shirt moving once. Slow rise past the parapet: roofs to the sea. | Two-tone chime. **01** loudspeaker, arriving from three streets at slightly different times. |
| 2 | 0:06 | Largo da Cisterna, high angle. A café table, a phone face up: no service. A waiter taps a card reader, gives up, waves the customer on. | **01** continues: "Telephones will return..." |
| 3 | 0:11 | A stair door in Rua das Amoras. Two wardens. One wipes his shoes on the mat before he rings. A door opens on the chain. | "Please remain at home. There is nothing you need to do." |
| 4 | 0:17 | Avenida da Reconstrução from the viaduct, long lens. White coaches nose to tail to the vanishing point, doors open, engines ticking. A driver eats an orange. | Line hiss. **02** "Eighty-four coaches..." |
| 5 | 0:23 | Records Annex, inside. A steel drawer standing open. Hands, ours, put a roll of film in an aluminium can, press the lid, turn it to the label: RECENSEAMENTO 4112. Behind, through wired glass, boiler smoke on a clear sky. | **03**, **04** "Keep it dry." The can goes into an inside pocket; a zip. |
| 6 | 0:35 | The stairwell, now from the runner's eyes and staying there. A thumb finds the radio key. Climbing, unhurried. | **05** "...Two clicks for yes." Click, click. |
| 7 | 0:41 | Still climbing. Light grows on the wall ahead. A card on the lift: *Elevador fora de serviço*. | **06** to **09**, pilot and handler. "How many am I collecting?" "Just the one." |
| 8 | 0:51 | The roof door. A hand on the bar, not yet pushing. A speaker grille beside it comes alive. | **10** "Would the colleague in Records please come down? You have left a drawer open." |
| 9 | 0:57 | The bar goes down. White, then the exposure settles and the city is there: east, sun behind the right shoulder, the hospital deck small and exact 800 m away. | Wind arrives. **11** "...East, over the roofs. Eight hundred metres." |
| 10 | 1:03 | No cut. The same eyes, the same step. A door bangs two floors down. The breath changes. The horizon steadies as the player's input takes the camera. | **12** "That's the stairs. Go." Control passes at the start of "Go", not after it. |

Hand-over: from shot 9 the camera already belongs to the player controller, driven by a recorded input. At `! control` the
recording blends out over 0.4 s. If the player moves early, their input wins at once and line 12 still plays. Skipping at any
time cuts to the first frame of shot 9 and plays **11** and **12**.

## The turn

Lines `turn.01` to `turn.09`, over live play. The helicopter must be visible when it breaks away: it banks left over the
rail yard, shows its belly, and the red dot slides off the canopy. The marker leaves the hospital when the handler says
"The pilot station", not before. The controller's apology comes last, as an afterthought. If the player is in a fight, the
scene waits up to 12 s for a gap, then plays anyway.

## The silence

`silence.01` to `silence.03`, once, in Act 3, at the first quiet moment within 350 m of the tower and at least 20 s after the turn.
Within 150 m it no longer waits for quiet, only for 8 s after the turn, because the ending needs it. After "You can see it from there" her carrier stays open for half a second: a
door, not close. Then it drops. From here every handler pool is off, including navigation. The pilot does not mention it
except as "Just us now."

## Extraction, about 45 seconds

First person throughout. The runner's body is real: hands shake, one knee gives.

| # | Time | Picture | Sound and line |
|---|------|---------|----------------|
| 1 | 0:00 | The gap between parapet and skid. A gloved hand, then a sleeve, then the cabin floor very close. | Rotor full. **01** "Got you. Sit. Sit down." Breath over everything. |
| 2 | 0:05 | The mole drops away beneath the open door. Two wardens on it, small, not shooting. One takes his cap off to see better. | The door slides shut; the rotor becomes a room. |
| 3 | 0:11 | The city whole, white in the sun, no smoke, nothing wrong with it. The line of coaches is moving. | **02** "Try your friend." |
| 4 | 0:15 | A thumb on the radio key. Two presses. The light on the radio stays dark. The pilot looks at it, then at the sea. | Click, click. Five seconds of rotor. |
| 5 | 0:22 | The pilot's profile. A small voice in his headset. | **03** "Helicopter over the harbour, this is Alvar... how many have you on board?" |
| 6 | 0:31 | He turns his head. The can is in the runner's hand; the label is towards him. He reads it. | Three and a half seconds. Nobody helps. |
| 7 | 0:35 | He faces front again. The horizon. | **04** "Alvar, Gaivota." **05** "Four thousand, one hundred and fourteen." |
| 8 | 0:40 | The can, the sea light moving on it. | Alvar does not answer. The carrier drops. Rotor. |
| 9 | 0:44 | The radio light comes on. | Click, click. Cut to black on the second. |

The last cut must land on the second click, not after it. Then silence for a full second, then the score screen.

## Failure, about 18 seconds, once per session

After the matching short line (`caught`, `fell` or `too_late`):

| # | Picture | Sound and line |
|---|---------|----------------|
| 1 | The runner's view from where it ended: stone, sky, a shoe. The can rolls a little way and lies flat. A glove picks it up and wipes it. | Wind. `failure.01`, the opening loudspeaker voice, equally pleasant: "The maintenance has finished early..." |
| 2 | Shot 1 of the intro again: the wall, the shirt, the roofs. | In one flat a telephone rings. Then the next flat. Then the whole city, hundreds, each at its own pitch and distance. |
| 3 | Hold. | Nobody picks up. After seven seconds, cut to black in the middle of a ring. |

The bible says no phones ring. This is the only place they do.

## Rules for the runtime

1. One voice on the runner's channel at a time. Higher `prio` interrupts only if it is at least 20 higher; otherwise it waits up
   to 2 s and is then dropped. A late line is worse than none.
2. After any line, 4 s of silence on the channel. In any minute the channel carries at most 12 s of speech, 8 s for lines under
   `prio` 60; scenes count. Only `prio` 80 and above, lines about staying alive, ignore both. Story beats are 70: they wait.
3. Within a pool choose at random among lines whose `needs` hold, never the last one used, and across runs prefer the least heard.
4. Pursuer lines are spatial and may overlap each other. They must be true. If the state behind a line ends before it starts,
   drop it.
5. Loudspeakers stop for no one. When the controller speaks on `pa`, duck him 6 dB under the handler and the pilot.
6. `once=1` is per run. Story beats (`story_*`) play in file order in quiet moments; a hard, fast run may finish without them.
7. Nobody ever announces a checkpoint, a control, a score or a tutorial. Those belong to the interface.
