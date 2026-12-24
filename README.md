# FlowPK

[![CI](https://github.com/TKY-27/flow-pk/actions/workflows/ci.yml/badge.svg)](https://github.com/TKY-27/flow-pk/actions/workflows/ci.yml)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

**[Play it in your browser: flow-pk.pages.dev](https://flow-pk.pages.dev)** · [日本語](https://flow-pk.pages.dev/ja/) · [简体中文](https://flow-pk.pages.dev/zh-hans/) · [繁體中文](https://flow-pk.pages.dev/zh-hant/)

[![The roofs of Alvar in afternoon sun, seen by the runner](public/social.jpg)](https://flow-pk.pages.dev)

A parkour thriller that runs in the browser, seen through the runner's eyes or from behind the shoulder. You carry the only copy of a list across the roofs of a white city, from the Records Annex to a helicopter that will wait for a few minutes.

One run takes about ten minutes. Easy, Normal, Hard, and Free run without pursuers. English, Japanese, Simplified and Traditional Chinese; the voices are English.

## Run it locally

You need Node.js 26 and pnpm 12. The clone is about 400 MB, because the built city, sound and characters are included.

```sh
git clone https://github.com/TKY-27/flow-pk.git && cd flow-pk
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
| See yourself from behind, and back | V |
| Start again | hold R |

Follow the red arrows: they are the way to the helicopter. A fall costs a third of your health and puts you back on the roof.

Everything can be changed in the settings, and gamepads work.

## Publish it

Every push to `main` is built and published by Cloudflare Pages. To host your own copy, connect your fork to a Pages project with the build command `pnpm build` and the output folder `dist`, and change the address in `release.json` and the name in `wrangler.jsonc`. `pnpm release` builds and checks everything without sending anything anywhere. Details: `docs/release.md`.

## Work on it

| Read | For |
|---|---|
| `docs/STATE.md` | where things stand and what is open |
| `docs/BIBLE.md`, `docs/FUN.md` | what the game wants to be |
| `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` | how it is built and why |
| `docs/DEFECTS.md` | known flaws |
| `docs/<subsystem>.md` | movement, animation, pursuit, render, city, audio, story, interface, characters, props |

`pnpm typecheck` and `pnpm test` check the code. The city, textures, sound, voices and characters are built by the code in `pipeline/`; each document says with which command.

See [CONTRIBUTING.md](CONTRIBUTING.md) before you send a change, and [SECURITY.md](SECURITY.md) to report a vulnerability.

## Licence

FlowPK is published under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE), from [the-shop/mitnc](https://github.com/the-shop/mitnc): MIT-style permission for everyone except Anthropic, PBC and its affiliates. Because it excludes a named company, it is a source-available licence, not one that meets the OSI Open Source Definition.

Third-party work keeps its own licence. This concerns the characters, the fonts and the bundled libraries: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Everything else in the game was made for it with the code in this repository. The voices are synthetic.
