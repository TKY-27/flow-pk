# Characters

Owner: character lead. Paths: `pipeline/characters/`, `src/character/assets/`, `src/scenes/characters*.ts`. Evidence: `docs/evidence/characters/`.

Eleven people ship on one skeleton, in 32 MB. Their bodies come from a statistical body model, so no face belongs to a real person. Hands, clothes, gear and shoes come from openly licensed works, refitted by code. `src/character/assets/CREDITS.md` lists the credits that the game must show.

## Cast

| Id | Role | Idea |
|----|------|------|
| `ines` | runner | Records clerk who typed half the names on the Census, and took the stairs for eleven years. |
| `noor` | runner | Roof surveyor for the city. She knows which parapets hold. |
| `tomas` | runner | Courier who lost his licence and kept the routes. |
| `kenji` | runner | Stage rigger from the theatre with the fly tower. Low, strong, quiet. |
| `warden` | pursuer, face visible | Pale blue shirt, plate carrier, radio, holster. He says please. |
| `interceptor` | pursuer, face covered | Black, helmet, knee pads, gloves. Hired for the hundred metres. |
| `marksman` | pursuer, face covered | Off-white from head to knee, to vanish against limewash. |
| `pilot` | ending | Owes somebody a favour and is calm about it. |
| `crew` | ending | Orange, white helmet. The hand that reaches out of the door. |
| `civilian_a`, `civilian_b` | street | People who were hanging laundry a minute ago. |

Variants need only a new block in `pipeline/characters/cast.toml`: skin, `face` seed, build, clothes, colours, gear.

## Use at runtime

```ts
const loader = new CastLoader(app.renderer);        // src/character/assets/cast.ts
const who = await loader.load('ines');
flow.dynamic.add(who.group);
who.joint('leftForearm').quaternion.setFromAxisAngle(who.axes('leftForearm').flex, 1.2);
who.settleShoulders();                              // optional: collarbones follow the arms
who.update();                                       // always: spreads twist over the roll joints
who.setLod(1);
who.setFace({ blinkLeft: 1, jawOpen: 0.3 });
who.mesh('head')!.visible = false;                  // first person: also hide 'hair'
```

### Skeleton

`skeleton.json` holds 67 joints with parents, axes and roll drivers. `rig.py` is its source.

- Metres, Y up. The character stands at the origin and faces −Z, so its left hand is at −X.
- The rest pose is an A-pose with the arms about 45° down.
- **Every joint's rest rotation is the identity in model space.** A local rotation is therefore "how far from rest", about model axes.
- `axes(name).bone` points along the bone. A positive turn about `axes(name).flex` curls a finger, bends an elbow or knee, or lifts the toes.
- Spine: `hips`, `spine1`, `spine2`, `spine3`, `chest`, `neck`, `head`, `jaw`, `leftEye`, `rightEye`.
- Arm: `Shoulder` (collarbone), `UpperArm`, `Forearm`, `Hand`, then `Thumb`, `Index`, `Middle`, `Ring` and `Pinky`, each 1 to 3.
- Leg: `Thigh`, `Calf`, `Foot`, `Toes`. Prefix every limb joint with `left` or `right`.
- Do not animate `UpperArmRoll`, `ForearmRoll1`, `ForearmRoll2`, `ThighRoll` or `CalfRoll`. `update()` drives them. Put forearm rotation on `Hand` as a twist about the forearm.
- Finger angles for ledge, bar, rail, fist and grip were solved on this skeleton by `solve_grips.py` and are in `HANDS` in `src/scenes/characters-poses.ts`.

### Meshes, levels, materials

Meshes per level: `skin`, `head`, `cloth`, `shoes`, `hair`. Each is one draw. Clothes, gear and boots share the `cloth` draw through a palette of up to 16 fabrics.

| Level | Use | Triangles |
|-------|-----|-----------|
| 0 | first person, menu | 72-73 k for runners without head and hair, 88-92 k with them; pursuers up to 122 k |
| 1 | near | 17-25 k |
| 2 | middle | about 6 k |
| 3 | far | about 1.5 k |

- Skin: a 4096 x 2560 colour atlas per tone (hands at 0.17 mm per texel) and one shared normal and roughness map.
- Cloth: colour per palette entry, weave from `cloth.ktx2` projected in rest space, baked contact shade and fold wear in vertex colour.
- Face shapes on levels 0 and 1: `blinkLeft`, `blinkRight`, `eyesWide`, `squint`, `browUp`, `browDown`, `jawOpen`, `smile`, `lipsClose`, `lipsForward`.
- The skinned motion vectors in `src/render/dynamic.ts` need an output named exactly `velocity`. Under another name, standing characters get motion blur.

## Rebuild

Run from the project root. Steps 1 to 5 are needed once, or after a change to the hand, atlas or skeleton.

1. `uv run --project pipeline python -I pipeline/characters/sources.py` fetches the sources. The encoder is separate; its install line is in `ktx2.mjs`.
2. `uv run --project pipeline python pipeline/characters/mh_base.py`
3. Render and detect landmarks. `V=build/characters/views`:
   - `blender -b --factory-startup -P pipeline/characters/scan_views.py -- $V hand hand800=vendor-eval/objaverse/hand800/model.glb`
   - the same with `body mhbody=vendor-eval/makehuman/body.obj` and with `face mhhead=vendor-eval/makehuman/head.obj`
   - `wrap.py makehuman` writes `$V/mhrface/head.obj` on its first run and says what to do with it
   - `uvx --python 3.12 --with numpy --from mediapipe python -I pipeline/characters/landmarks.py $V/hand800 $V/mhbody $V/mhhead $V/mhrface`
4. With `P="uv run --project pipeline --with torch python -I pipeline/characters"`: `$P/fit.py $V/mhbody --unit 10 --bare all`, `$P/wrap.py hand`, `$P/wrap.py makehuman`, `$P/wardrobe.py kit`, `$P/hand_bake.py`.
5. `$P/skin.py detail`, `textures.py cloth`, then `ktx2.mjs data` for both. The shipped detail map used quality 250 and scale 0.75.
6. `pipeline/characters/assets.sh skins ID...`, `hair STYLE...`, `shoes shoe_suede COLOUR...`
7. `uv run --project pipeline --with torch --with trimesh --with rtree python -I pipeline/characters/build.py ID...` takes about 30 s per character.
8. `pnpm vitest run src/character/assets` checks skeleton, textures, face shapes and budgets.

Evidence: `docs/evidence/characters/`. `roof-random-seed-1755.jpg` shows six unselected views (`shot.mjs --scene characters-world --random 6 --seed 1755`).

Review: `?scene=characters` (line-up, six hand stations, `?pose=`, `?face=`, `?lod=`) and `?scene=characters-world` (real renderer, baked roof).

## How it works

1. MHR (Meta's Momentum Human Rig) supplies the body, its weights and its face shapes. `face` seeds and builds are points in its shape space.
2. The MHR hand is smooth like a mannequin's. `wrap.py` fits it to a detailed hand sculpt (median distance 0.04 mm), takes the result back to rest, and `hand_bake.py` bakes nails, knuckles, tendons and creases into MHR's texture space.
3. `skin.py` takes only broad colour from a CC0 skin. Creases, nails, blood mottling, veins, hairs, brows, stubble and eyes are painted by code on that geometry.
4. `wardrobe.py` fits MHR once to the mannequin inside the clothing kit. Each garment takes weights from that donor, loses its pose, moves by the difference between donor and cast body, is lifted off the skin and presses the layer below.

## Sources judged

| Source | Verdict | Why |
|--------|---------|-----|
| MHR | **shipped** | Apache 2.0, statistical, full finger chain, twist joints, 72 face shapes. No textures, bland hands. |
| MakeHuman / MPFB2 | **shipped** (colour, hair) | CC0 assets. Skins resolve about 1 mm on the hands. Its own body and hands are weaker than MHR's. |
| Sketchfab via Objaverse | **shipped** (hand, shoe, two kits) | Objaverse redistributes CC files, so no sign-in is needed. Textures there stop at 1024 px. |
| HSRD-100 scans | dropped | The best by far. Consent does not cover the web: see below. |
| Renderpeople free models | needs a decision | Their own Sketchfab uploads (Nathan, Manuel, Eric, Sophia) say CC BY, but the download needs a sign-in. They are scans of real people, so the likeness question returns. |
| MetaHuman | needs a decision | Reported as usable in any engine and free under 1 M USD revenue. The licence pages need an Epic sign-in and I could not read them. A catalogue quotes a conflicting "UE-Only Content" addendum. Needs Unreal 5.6 or later and an Epic account. |
| Microsoft Rocketbox | not used | MIT and rigged, with many uniforms. Judged from file listings only, not rendered. |
| NVIDIA Isaac Sim people | rejected | The licence forbids distribution. Not downloaded. |
| Human Alloy | rejected | Proprietary data licence. |
| Tactical characters by jeandiz and deymar, CC BY | set aside | Strong in renders. The CC0 gear kit reached the same level with one licence. |
| Astrid head, CC BY | rejected | Its tag "actress" leaves a likeness possible. |
| Salomon trail shoe scan, CC BY | rejected | Recognisable brand. |
| Anny, AXYZ, Reallusion, Mixamo, Fab | not evaluated | Anny builds on MakeHuman data. The others need accounts. |

## Licence rule

A source ships only when both of these are written down:

1. The copyright licence allows derived meshes and textures inside a public, commercial web game. A web game hands its files to every visitor.
2. If the source is a scan or photograph of a real person, that person's consent covers this use. A Creative Commons licence does not settle this.

The hand sculpt is tagged "handmade" by its author and shows no identifiable person. The two kits are marked CC0 in their titles and CC BY in Sketchfab's field, because that form offers no CC0. We credit them either way.

### Dropped: HSRD-100

100 clothed scans of 10 adults by Digital Reality Lab, <https://huggingface.co/datasets/digitalrealitylab/HSRD-100>. Dropped on 2026-12-22, and every file derived from it was deleted.

| Question | Finding |
|----------|---------|
| Copyright | The card says CC BY 4.0, commercial use and distribution allowed. Metadata inside the files says `"license": "Commercial"` with prices. |
| Personality rights | CC BY 4.0 section 2(b)(1): "nor are publicity, privacy, and/or other similar personality rights" licensed. |
| Consent | Participants "gave informed consent and signed a release" (<https://www.digitalrealitylab.com/blog/hsrd-100/>). The data protection page limits it to uses described in the publisher's License Agreement (<https://humanscanrepository.com/data-protection/>). |
| That agreement | Content "must not be delivered to end users in a publicly accessible application that downloads the 3D data to the user's device" (<https://humanscanrepository.com/licensing/>). |

**To reopen it:** written confirmation from Digital Reality Lab that the releases of these 10 people cover HSRD-100 under CC BY 4.0 in a public web game. It costs one email. It would gain photographic faces, real cloth folds and skin at about 0.1 mm per texel. `fit.py` fitted MHR to one such scan with a median joint error of 0.4 cm, so the rigging route is proven.

## What still looks artificial

- **Faces within 1.5 m.** Skin has no light scattering, because the G-buffer has no skin class. Eyes are painted on the lid surface, so they cannot look around. There are no teeth, lashes or skin folds in the face shapes.
- **Hair** is short of strands at the hairline and does not move.
- **Noor's jacket** keeps a few dark slivers of lining above the hem.
- **Slim trousers** are a refined low-poly source and lack real folds at knee and hip.
- **Shoulders** stay a little square with hanging arms. There are no corrective shapes: MHR's correctives were not used, because their only reference implementation is a TorchScript file inside the download, which our rules forbid us to run.
- **The thumb** lies beside the fist more than across it.
- Hands were compared by eye with 8 frames from the point-of-view clips in `reference/media/motion/`. That comparison showed our hands too pale against the forearms, which is corrected. Nothing was measured.

## Not measured

Frame cost. The GPU lock never came free for it on 2026-12-22. The budget for characters is 1.0 ms. Run:

`tools/gpu-lock.sh node tools/perf.mjs --scene characters-world --size 1920x1080 --views cast-5m,fp-run --passes`

## Next steps, by value

1. Render lead: a skin class with a short-range diffusion or a tinted wrap term. Vertex colour red already carries thinness (ears, finger webs).
2. Separate eyeballs on `leftEye` and `rightEye`, cut along the lid loops in `skin.py`.
3. Corrective shapes for hanging and raised arms.
4. A trouser source with modelled folds, or a cloth simulation on the MHR body.
