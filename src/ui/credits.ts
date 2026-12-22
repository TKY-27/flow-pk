import type { Key } from './i18n';

/** Third-party work we ship. A track that adds some adds its line here; the licence text ships with the game. */
interface Entry {
  name: string;
  by: string;
  licence: string;
  /** The licence text. */
  text: string;
  /** Where the work comes from, for licences that ask for it. */
  source?: string;
}
const CC_BY = 'https://creativecommons.org/licenses/by/4.0/';
const CC0 = 'https://creativecommons.org/publicdomain/zero/1.0/';

export const CREDITS: readonly { title: Key; note?: Key; entries: readonly Entry[] }[] = [
  {
    title: 'credits.type',
    entries: [
      { name: 'Archivo', by: 'The Archivo Project Authors, Omnibus-Type', licence: 'SIL Open Font License 1.1', text: '/assets/fonts/OFL-Archivo.txt' },
      { name: 'Noto Sans JP, SC, TC', by: 'Adobe, Google', licence: 'SIL Open Font License 1.1', text: '/assets/fonts/OFL-NotoSans.txt' },
    ],
  },
  {
    title: 'credits.software',
    entries: [
      { name: 'three.js', by: 'three.js authors', licence: 'MIT', text: '/assets/ui/LICENSE-three.txt' },
      // Not shipped: they performed the voices. See docs/story/voice.md.
      { name: 'VoxCPM2', by: 'OpenBMB', licence: 'Apache License 2.0', text: 'https://www.apache.org/licenses/LICENSE-2.0' },
      { name: 'Qwen3-TTS', by: 'Qwen team, Alibaba Cloud', licence: 'Apache License 2.0', text: 'https://www.apache.org/licenses/LICENSE-2.0' },
    ],
  },
  {
    // Every row of src/character/assets/CREDITS.md. tests/ui/credits.test.ts fails when one is missing.
    title: 'credits.people',
    note: 'credits.people.note',
    entries: [
      { name: 'Momentum Human Rig (MHR) 1.2.2', by: 'Meta Platforms, Inc.', licence: 'Apache License 2.0', text: '/assets/ui/LICENSE-MHR.txt', source: 'https://github.com/facebookresearch/MHR' },
      { name: 'Hand', by: 'sanik.pdo', licence: 'CC BY 4.0', text: CC_BY, source: 'https://sketchfab.com/3d-models/hand-5c1724f394154062bd5a9af9538ef791' },
      { name: 'FREE SHOE MODEL', by: 'mo7amed85 (SHARK FIN)', licence: 'CC BY 4.0', text: CC_BY, source: 'https://sketchfab.com/3d-models/free-shoe-model-a71caa1ee72843e7aa4f28db13575cbe' },
      { name: 'Clothing_And_Character_Kit 1.0', by: 'britdawgmasterfunk', licence: 'CC BY 4.0', text: CC_BY, source: 'https://sketchfab.com/3d-models/clothing-and-character-kit-10-fbx-cc0-77da31c1350343f9ae2f9ef4cb228b8a' },
      { name: 'Military Character Kit 1.1', by: 'britdawgmasterfunk', licence: 'CC BY 4.0', text: CC_BY, source: 'https://sketchfab.com/3d-models/military-character-kit-11-cc0-bf37b98b99534ed2b5eb4507f0564e1d' },
      { name: 'MakeHuman system assets', by: 'MakeHuman team', licence: 'CC0 1.0', text: CC0, source: 'https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html' },
      { name: 'Skin “indian female enhanced”', by: 'cutoff3d', licence: 'CC0 1.0', text: CC0, source: 'https://static.makehumancommunity.org/assets/assetpacks/skins01.html' },
      { name: 'Skin “male african middleage”', by: 'Mindfront', licence: 'CC0 1.0', text: CC0, source: 'https://static.makehumancommunity.org/assets/assetpacks/skins02.html' },
      { name: 'Hair “hair bun brown”', by: 'RehmanPolanski', licence: 'CC0 1.0', text: CC0, source: 'https://static.makehumancommunity.org/assets/assetpacks/hair01.html' },
    ],
  },
];
