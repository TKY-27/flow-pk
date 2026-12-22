# Decision log (append only)

| # | Date | Decision | Why | Status |
|---|------|----------|-----|--------|
| 1 | 2026-12-22 | three.js r188 `WebGPURenderer` with TSL and WGSL. WebGPU is required; other browsers get a localised message. | Headless Chrome 159 on the M5 exposes WebGPU with ASTC, BC, subgroups and timestamps. Compute culling and temporal passes need it. A WebGL2 fallback would cap quality for everyone. | accepted |
| 2 | 2026-12-22 | The static city is lit by offline path-traced lightmaps (Cycles) plus a real-time sun. Dynamic objects use a baked probe volume. | White architecture is mostly bounce light. Path-traced indirect light is the largest single realism gain and costs almost nothing at runtime. Sun and time are fixed. | accepted |
| 3 | 2026-12-22 | One uber-material over texture arrays for the whole static world. | Few pipelines, few draws, uniform look, and GPU-driven culling stays possible. | accepted |
| 4 | 2026-12-22 | Deterministic fixed-step simulation, separate from rendering, runs in Node. | Frame-rate independence, replayable bots, regression tests without a GPU. | accepted |
| 5 | 2026-12-22 | Jolt physics (WASM) for shape queries, ragdolls and debris. The player is a custom controller over shape queries. | Motorised ragdolls and robust mesh queries. The movement lead may overturn this with measurements. | provisional |
| 6 | 2026-12-22 | Strict reading of the asset rule. Only characters, with their rigs, clothing and materials, may be premade. Textures, animation, sound, music and voice come from our own code and locally run tools. Mocap may calibrate, not ship. | User requirement. | accepted |
| 7 | 2026-12-22 | No push to the GitHub repository `flow-pk`. It is public and holds an earlier project. | The user requires a private repository. | accepted |
| 8 | 2026-12-22 | All delegated work runs on Claude Opus 5.6. | User requirement. | accepted |
