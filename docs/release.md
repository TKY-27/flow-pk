# Release

Owner: integration. Code: `tools/release/`, `release.json`, `wrangler.jsonc`, the head and foot of `index.html`.

```sh
pnpm release              # type check, build into dist/, and every check below on this machine. Nothing leaves it
# With other people's unfinished work in the checkout, build from a commit:
mkdir build/release && git archive HEAD -- . ':!docs' ':!pipeline' | tar -x -C build/release && ln -s ../../node_modules build/release/node_modules && cd build/release && pnpm release
```

Live at <https://flow-pk.pages.dev> (Cloudflare Pages).

## How it is published

The Cloudflare Pages project `flow-pk` is connected to this GitHub repository. A push to `main` runs `pnpm build` and publishes `dist/`; another branch gets a preview. Run `pnpm release` before you push: Cloudflare only builds, it does not run the checks.

- `.node-version` and `packageManager` in `package.json` choose the versions of Node.js and pnpm there.
- `address` in `release.json` is the only place for the address: canonical, hreflang, Open Graph, sitemap and robots follow.
- `wrangler.jsonc` names the project and its output folder. There is no code, no binding and no secret, only files.

## What the build does

| Part | File |
|---|---|
| Hashes in every name under `/assets/`; test worlds and unused hero props stay behind; `.glb`, `.bin` and large `.json` stored as `.gz` | `tools/release/assets.mjs`, a Vite plugin. `virtual:assets` maps source names to release names; `assetUrl` and `fetchAsset` in `src/core/fetch.ts` use it |
| The city's levels in their own format, a third smaller than the export, and the same picture to the last bit up close | `src/world/mesh-file.ts` (both directions), `tools/release/level.mjs` (rounding by distance), `tests/game/mesh-file.test.ts` |
| Four pages, `/`, `/ja/`, `/zh-hans/`, `/zh-hant/`: title, description, Open Graph, hreflang, structured data, and the text about the game | `tools/release/pages.mjs` |
| `_headers`: security policy with the hashes of what stands inside the pages, `immutable` for `/assets/`, revalidation for pages | `headers()` in the same file |
| Icons from the letters of the wordmark; the picture for links from a frame of the game | `node tools/release/pictures.mjs [--frame FILE.png]` |

Compressed files are kept in `node_modules/.cache/flowpk-gz` by the hash of their content. The first build takes about a minute, later ones 5 seconds.

Cloudflare compresses text, JSON, JavaScript and wasm on the way, but not `model/gltf-binary` or `application/octet-stream`
([list](https://developers.cloudflare.com/speed/optimization/content/compression/), read 2026-12-22). That is why those are stored
packed and opened in the page with `DecompressionStream`. Limits of static assets: 25 MiB a file, 20,000 files on the free plan.

## Without WebGPU

The page shows the text about the game and a localised message at once and loads about 0.3 MB instead of the game. The same text is in
the source of the page for crawlers. A graphics card without BC textures (phones, some tablets) gets the same page a moment later.

## Load order

1. The page asks for the small index files itself (`FIRST` in `assets.mjs`), only where there is WebGPU.
2. Title: chunks, light and small textures that the title camera sees, and houses within 120 m behind it for their shadows. Meanwhile
   three workers fetch and build the ground.
3. Playable: navigation, the chosen runner, coarse houses within 500 m behind the camera. The streamer keeps to what is due.
4. Then (`playable()` in `game.ts`): detail 60 m ahead, sound of the body, the rest of the light, the score, pursuers, guns, drones, the
   helicopter, films, full textures (spread over frames).

## Measured, 2026-12-23, M5, the finished city

Release built from ad1dba7. Load: one cold run each at 100 Mbit/s and 20 ms, `node tools/play/dist.mjs --measure`, on a machine shared with
other agents.

| | First playable (12-22) | Before the last pass | Now | Budget |
|---|---|---|---|---|
| Title | 11.4 s, 75 MB | 6.5 s, 53 MB | 8.1 s, 54 MB | |
| Ready to play | 16.3 s | 10.4 s, 77 MB | 8.9 s, 61 MB | 15 s, 60 MB |
| In control, through the menus | 19.4 s | 11.2 s | 9.8 s, 71 MB | |
| Everything | 235 MB | 282 MB | 282 MB in 3,153 files, largest 4.7 MB | 220 MB |

The title waits 1.6 s longer because the ground is built at the same time; the game can be played 1.5 s sooner. Of the total, 156 MB
are the city (houses 100), 46 people, 42 textures, 19 hero props, 16 sound and voices. A player loads only what they come near.

Frames at 1920x1080, High, under the GPU lock, six seconds each at six places of real runs (roofs with people, hospital, mole, tower):
GPU p95 6.9 to 12.6 ms, worst 15.8; CPU p95 4.6 to 7.1 ms, worst 16.7. An earlier pass with the machine busier: seven of eight places p95
12 to 14.4 ms, the hospital 16.7. `node tools/play/moments.mjs`; `docs/evidence/game/frame-times-2026-12-23.json` holds the earlier pass.

Whole runs with all films: five, by bots, on Easy, Normal and Hard, one of them in the release under `wrangler dev`. Four got out after 604
to 627 s, one was caught; no console errors (`node tools/play/story.mjs`).

| Browser | What was tried |
|---|---|
| Chrome 159 | whole runs, films, score, restart; the release under its security policy |
| WebKit 27.2 (Playwright) | starts, sound runs, first seconds of play. Not Safari itself, no whole run |
| Firefox 162 (Playwright, headless) | has no graphics adapter there, so only the page for browsers without WebGPU: after 0.3 to 0.7 s |
| Edge | not on this machine |
