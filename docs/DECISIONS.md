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
| 9 | 2026-12-22 | The handler is a retired building inspector, unnamed on air. She is on the list; only a found paper says so. | A reason to know every roof and stair, a syntax of her own, and useful lines that are also character. Nobody explains it aloud. | accepted by narrative, open to challenge |
| 10 | 2026-12-22 | The runner answers with two radio clicks because "they keep voices". The last sound of the game is the handler's two clicks, after the last line: "Four thousand, one hundred and fourteen." | Makes the silent runner a story fact instead of a convention, and pays off the 4,112 without explaining it. | accepted by narrative, open to challenge |
| 11 | 2026-12-22 | Exception to "no phones ring": in the failure ending the phones come back and ring across the city, unanswered. | The rule makes the one exception land. It is the only place they ring. | proposed to producer |
| 12 | 2026-12-22 | Voice tools are their own uv project in `pipeline/voice/`, not in `pipeline/`. | Speech models pin large packages (MLX, torch, transformers) that no other pipeline step needs. | accepted |
| 13 | 2026-12-22 | Typefaces are treated as software dependencies. We may ship subset fonts under the SIL Open Font License. Any display lettering or logo is drawn by our code. | Japanese, Simplified and Traditional Chinese need thousands of professionally drawn glyphs, and system fonts differ per machine. | accepted by producer, to be flagged to the user |
| 14 | 2026-12-22 | Decision 11 (phones ring only in the failure ending) is approved. | It uses the bible's rule instead of breaking it. | accepted |
