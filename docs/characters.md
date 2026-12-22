# Characters

Owner: character lead. Paths: `pipeline/characters/`, `src/character/assets/`, `src/scenes/characters*.ts`.

## Licence rule

A source ships only when both of these are written down here:

1. The copyright licence allows derived meshes and textures inside a public, commercial web game. A web game hands its files to every visitor.
2. If the source is a scan or a photograph of a real person, that person's consent covers this use. A Creative Commons licence does not settle this.

## Dropped: HSRD-100 scans (decided 2026-12-22)

HSRD-100 is 100 clothed full-body scans of 10 adults by Digital Reality Lab, at <https://huggingface.co/datasets/digitalrealitylab/HSRD-100>. It was the most realistic source found by a wide margin. **It is dropped because the likeness consent does not demonstrably cover a web game.** Everything downloaded and every derived file has been deleted, including parts without faces.

| Question | Finding | Verdict |
|----------|---------|---------|
| Copyright | The dataset card says CC BY 4.0 with "Commercial use allowed", "Modification allowed" and "Distribution allowed". The metadata inside the files says `"license": "Commercial"` and gives prices, which contradicts the card. | allowed by the card |
| Personality rights | CC BY 4.0 section 2(b)(1): "nor are publicity, privacy, and/or other similar personality rights" licensed. | not granted |
| Consent | The publisher says every participant "gave informed consent and signed a release" (<https://www.digitalrealitylab.com/blog/hsrd-100/>). Its data protection page limits that release to uses described in its License Agreement (<https://humanscanrepository.com/data-protection/>). | scope limited |
| Scope of that agreement | Content "must not be delivered to end users in a publicly accessible application that downloads the 3D data to the user's device" (<https://humanscanrepository.com/licensing/>). The licensing guide names WebGL and Three.js. | excludes this game |

**What would reopen it:** written confirmation from Digital Reality Lab that the releases of these 10 people cover HSRD-100 under CC BY 4.0 in a public web game. It costs one email from the user. It would gain photographic faces, real cloth folds and skin at about 0.1 mm per texel.

## Tools that remain

| File | Does |
|------|------|
| `mhr.py` | Meta MHR body model from plain arrays. Reproduces the bind mesh to 0.00005 cm. |
| `scan_views.py`, `landmarks.py` | Render any human mesh from 24 cameras, detect landmarks, triangulate them in 3D. |
| `fit.py`, `fit_look.py` | Fit MHR to that mesh, to get joints and skin weights for a source that has no rig. |
| `eval_render.py` | Candidate line-up under the sun of `pipeline/world.toml`. |
