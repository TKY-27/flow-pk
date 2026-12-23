# Contributing

Bug reports and focused pull requests are welcome. For a larger change, open an issue first.

1. Run `pnpm install`, then `pnpm dev --port 5170`. You need a desktop browser with WebGPU.
2. Read `docs/ARCHITECTURE.md` and the document of the part you change. Known flaws are in `docs/DEFECTS.md`.
3. Run `pnpm typecheck` and `pnpm test`. For a visible change, add a screenshot or a short video to the pull request.

In a bug report, name your browser, operating system and graphics card, and say what you did and what happened.

Only add third-party work whose licence allows redistribution, and list it in `THIRD_PARTY_NOTICES.md` and `src/ui/credits.ts`. Your contribution is published under the licence of this project, MITNC-1.0 (`LICENSE`).
