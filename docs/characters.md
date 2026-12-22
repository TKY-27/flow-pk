# Characters

Owner: character lead. Paths: `pipeline/characters/`, `src/character/assets/`, `src/scenes/characters*.ts`. Evidence: `docs/evidence/characters/`.

Seventeen people ship on one skeleton. Their bodies come from a statistical body model, so no face belongs to a real person. Hands, clothes, gear and shoes come from openly licensed works, refitted by code. `src/character/assets/CREDITS.md` lists the credits that the game must show.

## Cast

| Id | Role | Idea |
|----|------|------|
| `ines` | runner | Records clerk who typed half the names on the Census, and took the stairs for eleven years. |
| `noor` | runner | Roof surveyor for the city. She knows which parapets hold. |
| `tomas` | runner | Courier who lost his licence and kept the routes. |
| `kenji` | runner | Stage rigger from the theatre with the fly tower. Low, strong, quiet. |
| `warden`, `warden_b`, `_c`, `_d` | pursuers, faces visible | Pale blue shirts, dark trousers, holster. Two wear a plate carrier, one a navy jacket. They say please. |
| `interceptor`, `interceptor_b`, `_c`, `_d` | pursuers | Black, gloves. Three show their faces and run in light kit; only `interceptor` has helmet and balaclava. |
| `marksman` | pursuer, face covered | Off-white from head to knee, to vanish against limewash. |
| `pilot` | ending | Owes somebody a favour and is calm about it. |
| `crew` | ending | Orange, white helmet. The hand that reaches out of the door. |
| `civilian_a`, `civilian_b` | street | People who were hanging laundry a minute ago. |

`PEOPLE` in `src/character/assets/people.ts` lists who can stand in for a kind of pursuer. A new person needs a block in `pipeline/characters/cast.toml` and an entry there. `like = "warden"` takes over everything the block does not name. Look at a `face` seed before using it: about one in five is a caricature.

## Use at runtime

```ts
const loader = new CastLoader(app.renderer);        // src/character/assets/cast.ts
const who = await loader.load('ines');
flow.dynamic.add(who.group);
who.joint('leftForearm').quaternion.setFromAxisAngle(who.axes('leftForearm').flex, 1.2);
who.settleShoulders();                              // optional: collarbones follow the arms
who.update(dt);                                     // always: spreads twist over the roll joints, moves clothes and hair
who.setLod(1);
who.setFace({ blinkLeft: 1, jawOpen: 0.3 });
who.mesh('head')!.visible = false;                  // first person: also hide 'headparts' and 'hair'
who.toil(dt, effort, newHolds, rolling, scraped);   // sweat, dust, lime, scrapes; `Actor` does it for the runner
who.wash(seed);                                     // clean, or as worn as the seed says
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

Meshes per level: `skin`, `head`, `headparts` (eyeballs, teeth, tongue; levels 0 and 1), `cloth`, `shoes`, `hair`. On levels 0 and 1 the loose part of clothes and hair is a second mesh, `cloth loose` or `hair loose`, which the solver writes. Each is one draw. Clothes, gear and boots share the `cloth` draw through a palette of up to 16 fabrics.

| Level | Use | Triangles |
|-------|-----|-----------|
| 0 | first person, menu, within 4.5 m | under 80 k for runners without head and hair |
| 1 | 4.5 to 20 m | under 25.5 k |
| 2 | middle | about 6 k |
| 3 | far | about 1.5 k |

- Skin: a 4096 x 2560 colour atlas per tone (hands at 0.17 mm per texel) and one shared normal and roughness map, an AVIF of 1 MB. `skin-detail.ktx2` and `hair-*.ktx2` are unused predecessors, kept out of the build by the glob in `cast.ts`; they can be deleted.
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
5. `$P/skin.py detail`, `textures.py cloth`, then `ktx2.mjs data` for both. The detail map then goes through `avif.py build/characters/maps/detail.png src/character/assets/skin-detail.avif 3072 86`. `hair.py strands build/characters/maps/hair-strands.png` makes the strand texture; pack it with `avif.py ... hair-strands.avif 1024 72`.
6. `pipeline/characters/assets.sh skins TONE...`, `shoes shoe_suede COLOUR...`
7. `uv run --project pipeline --with torch --with trimesh --with rtree python -I pipeline/characters/build.py ID...` takes about 40 s per character on a quiet machine, and 5 s when only face, hair or skin changed: `dressed` keeps finished clothes in `build/characters/wraps/dressed`. Run up to three side by side, with one process each.
8. `pnpm vitest run src/character/assets` checks skeleton, textures, face shapes and budgets.

Evidence: `docs/evidence/characters/`. `roof-random-seed-1755.jpg` shows six unselected views (`shot.mjs --scene characters-world --random 6 --seed 1755`).

Review: `?scene=characters` (line-up, six hand stations, `?pose=`, `?face=`, `?lod=`) and `?scene=characters-world` (real renderer, baked roof).

## How it works

1. MHR (Meta's Momentum Human Rig) supplies the body, its weights and its face shapes. `face` seeds and builds are points in its shape space.
2. The MHR hand is smooth like a mannequin's. `wrap.py` fits it to a detailed hand sculpt (median distance 0.04 mm), takes the result back to rest, and `hand_bake.py` bakes nails, knuckles, tendons and creases into MHR's texture space.
3. `skin.py` takes only broad colour from a CC0 skin. Creases, nails, blood mottling, veins, hairs, brows, stubble and eyes are painted by code on that geometry.
4. `wardrobe.py` fits MHR once to the mannequin inside the clothing kit. Each garment takes weights from that donor, loses its pose, moves by the difference between donor and cast body, is lifted off the skin and presses the layer below. `outer`, `patch` and `even` drop lining, close holes and smooth hems.
5. **Clothes move** (`cloth.ts`, `cloth.wgsl`). Every loose vertex is a particle on a leash around its skinned place. It keeps its distance to 8 neighbours along edges and 8 about 3 cm away, and stays above the skin. What a joint compresses buckles into folds; wind, gravity and the acceleration of the body swing the rest. Fabric is a few percent longer than its shape (`ease` in `materials.ts`), or there would be nothing to fold. Everybody is solved in the same dispatches, 1 to 4 steps a frame. The cost is memory bandwidth, so vertices and rounds count, not dispatches. `cloth-data.ts` prepares a mesh in a worker. The first draw of a frame starts the solver; nobody has to call it.
6. **Hair** (`hair.py`) is grown in ribbons along a comb direction from a hairline measured on the face. Styles are the table `STYLES`. Tails and bobs swing by the same solver.
7. **Eyes and mouth** (`face.py`). The body model stretches skin over both openings. It is cut out, lids and lips turn inwards, and eyeballs, lashes, teeth and tongue stand behind. The shader refracts the iris and lets the lids shade the ball.
8. **Light** (`src/render/wgsl/flesh.wgsl`), class 3 of the G-buffer. Skin gathers sunlight from nine places within about 6 mm, wider for red. Light from behind passes thin parts, by the depth in the shadow map. Hair has the three lobes of Marschner's model.

| Mesh | Vertex channel | Meaning |
|------|---------|---------|
| `skin`, `head` | red, green, blue, alpha | 1 palm, 0 knuckles, 0.5 elsewhere; openness; 0 for lashes and scalp under hair; 0 on wet lids and lips |
| `cloth` | red, green, blue; texture coordinates | openness, garment over 15, ridges; way out of the body, room, freedom (`play` in `build.py`) |
| `hair` | red, green, blue | shade, tone of the lock, freedom to swing |
| `headparts` | alpha | 1 eyeball; else the colour is in red, green, blue |

Review: `node tools/closeup.mjs --who ID` shows somebody running at arm's length from several cameras. `?scene=characters-world&turn=160&face=jawOpen:0.4&gaze=0.2,0&wear=0.5,0.3,0.2,0` shows faces.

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

- **Collars of the tee** are still a little ragged at the band, in spite of `overlap` in `cast.toml`.
- **Hair in motion** shows some dither noise, and hair tied back starts in blocks at the temple.
- **The skin tone `brown`** has make-up baked into its source: black lips and lids. Nobody wears it.
- **Shoulders** have no corrective shapes. Laces do not move.
- **Skin colour**: footage from an action camera has red to green at 1.25 to 1.45. Ours had 1.65 to 1.85; the correction in `materials.ts` was set from that and not measured again.
- **Not looked at:** the voice lines on the new mouth, a real hunt with the new pursuers, slow motion, 30 frames a second.

## Measured

2026-12-22, 1080p High under the GPU lock, on a busy machine at about 19 ms a frame, which means three solver steps instead of two. Runner and eight others against the bare roof, clothes only, before skin, eyes and hair were added:

| View | Whole GPU frame | Cloth pass | Main thread |
|------|-----------------|------------|-------------|
| people at 5 m | +0.9 ms | 2.7 ms, overlapping others | +0.9 ms |
| people at 15 m | +1.0 ms | 0.7 ms | +0.7 ms |
| first person | +0.9 ms | 1.3 ms | +1.0 ms |
| everybody at 2 m | +2.9 ms | 4.2 ms | +1.1 ms |

The budget is 1.5 ms and 0.7 ms. The main thread is over it, mostly draw calls. **Skin, eyes and hair have no measurement yet.** Run `tools/gpu-lock.sh node tools/perf.mjs --scene characters-world --param cast=warden,warden_b,interceptor,interceptor_b,marksman,tomas,noor,kenji --param who=ines --views cast-2m,cast-5m,cast-15m,fp-run --passes`, then again with `--param hide=1`.

## Next steps, by value

1. Measure skin, eyes and hair, and bring the main thread under budget: fewer draws per person.
2. Collars of the tee, then faces at 1 m on random frames of a real run.
3. Corrective shapes for hanging and raised arms.
4. A licensed scan would still add photographic pores, asymmetry and wrinkles to faces, and real folds in the garments at rest.
