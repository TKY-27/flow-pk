# FlowPK

A first-person parkour thriller that runs in the browser. You carry the only copy of a list across the roofs of a white city, from the Records Annex to a helicopter that will wait for a few minutes.

One run takes about ten minutes. Easy, Normal, Hard, and Free run without pursuers. English, Japanese, Simplified and Traditional Chinese; the voices are English.

## Play it here

```sh
pnpm install
pnpm dev --port 5170     # then open http://127.0.0.1:5170 in Chrome, with headphones
```

It needs WebGPU and a desktop graphics card. Whole runs were played in Chrome on an Apple M5. WebKit, the engine of Safari, starts and plays the first seconds in tests; Safari itself, Edge and other graphics cards have not been tried. A browser without WebGPU gets a page that says so.

| | Keyboard and mouse |
|---|---|
| Run | W A S D |
| Jump, vault, climb | Space |
| Slide, roll, let go; over a railing and down a facade | Shift |
| Punch whoever is near, or shoot if you picked up a gun | left mouse button |
| Start again | hold R |

Follow the red arrows: they are the way to the helicopter. A fall costs a third of your health and puts you back on the roof.

Everything can be changed in the settings, and gamepads work.

## Publish it

`docs/release.md` has the steps. In short: put the address into `release.json`, run `node_modules/.bin/wrangler login`, then `pnpm deploy:cloudflare`. `pnpm release` builds and checks everything without sending anything anywhere.

## Work on it

| Read | For |
|---|---|
| `docs/STATE.md` | where things stand and what is open |
| `docs/BIBLE.md`, `docs/FUN.md` | what the game wants to be |
| `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` | how it is built and why |
| `docs/DEFECTS.md` | known flaws |
| `docs/<subsystem>.md` | movement, animation, pursuit, render, city, audio, story, interface, characters, props |

`pnpm typecheck` and `pnpm test` check the code. The city, textures, sound, voices and characters are built by the code in `pipeline/`; each document says with which command.

Everything except the characters comes from our own code. The sources of the characters and their licences are in `src/character/assets/CREDITS.md` and on the credits page of the game.
