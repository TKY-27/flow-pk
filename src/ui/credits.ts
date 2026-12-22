import type { Key } from './i18n';

/** Third-party work we ship. A track that adds some adds its line here; the licence text ships with the game. */
export const CREDITS: readonly { title: Key; entries: readonly { name: string; by: string; licence: string; text: string }[] }[] = [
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
];
