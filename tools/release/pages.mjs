// The words around the game: one page per language, for search engines, for links in messages, and for people whose browser cannot run
// it. Everything said here is true of the game as it is. No numbers, prices, reviews or dates that nobody has confirmed.
// `address` in release.json is the one place that knows where the game lives.
import { readFileSync } from 'node:fs';

export const { address } = JSON.parse(readFileSync(new URL('../../release.json', import.meta.url), 'utf8'));
if (!/^https:\/\/[^/]+$/.test(address)) throw new Error('release.json: "address" has to look like https://example.org, without a slash at the end');

/** Name of the picture in public/, drawn by tools/release/pictures.mjs. */
const PICTURE = { file: 'social.jpg', width: 1200, height: 630 };

/** `path` is where a page lives, `og` how Open Graph writes the language. Japanese and Chinese have not been read by a native speaker. */
export const PAGES = [
  {
    lang: 'en', path: '/', og: 'en_GB', name: 'English',
    title: 'FlowPK: a first-person parkour thriller in your browser',
    description: 'Carry the only copy of a list across the roofs of a white city while the government that wants it back closes in. A first-person parkour thriller that runs in the browser.',
    picture: 'The roofs of Alvar in afternoon sun, seen by the runner.',
    lead: 'You carry the only copy of a list across the roofs of a white city, at two in the afternoon, and you are good at this.',
    parts: [
      { title: 'The run', text: ['The Interior Directorate has switched off the telephones of Alvar for “maintenance”. In the quiet it means to collect the 4,112 people on a list. You worked in Records, and you have the film. It cannot be sent, so it has to be carried.', 'East of you a rescue helicopter is on its way to a roof. The pilot can wait there for ninety seconds. In your ear, a retired building inspector who knows every stair in the city.'] },
      { title: 'How it plays', list: ['Run, vault, climb, hang, swing and drop. An edge that would hold a person holds you: ledges, pipes, rails, scaffolding.', 'Red arrows show the way; how you take it is up to you. There is no stamina bar. A deadly fall costs a third of your health and puts you back on the roof.', 'Officers, trained runners, marksmen and drones know only what they have seen and what their radios tell them. Break their line of sight and they search.', 'Easy, Normal and Hard change the hunt. The city and your body stay the same.'] },
      { title: 'What you need', list: ['A computer with a current version of Chrome or Edge. The city is drawn with WebGPU.', 'Keyboard and mouse, or a controller. Headphones help.', 'Voices in English. Text and subtitles in English, Japanese, Simplified and Traditional Chinese.'] },
    ],
    start: 'Play FlowPK', languages: 'Languages',
  },
  {
    lang: 'ja', path: '/ja/', og: 'ja_JP', name: '日本語',
    title: 'FlowPK：ブラウザーで走る一人称パルクール・スリラー',
    description: '白い街の屋上を、たった一つの名簿を持って走る。取り戻そうとする政府が迫る。ブラウザーで動く一人称視点のパルクール・スリラー。',
    picture: '午後の日差しを受けるアルヴァルの屋上。走者の目線。',
    lead: '午後2時、白い街の屋上。この世に一つしかない名簿を運ぶ。あなたは、それが得意だ。',
    parts: [
      { title: '走る理由', text: ['内務総局は「保守」の名目でアルヴァルの電話を止めた。その静けさの中で、名簿に載った4,112人を集めるつもりだ。記録課にいたあなたの手には、そのフィルムがある。送ることはできない。だから、運ぶ。', '東の屋上へ、救難ヘリコプターが向かっている。操縦士が待てるのは90秒。耳元の無線には、街の階段をすべて知る元建築検査官の声。'] },
      { title: '遊び方', list: ['走る、跳び越える、登る、ぶら下がる、振る、降りる。人を支えられる縁なら、あなたも支える。窓台、配管、手すり、足場。', '赤い矢印が道を示す。どう進むかは自由で、スタミナの制限もない。命に関わる高さから落ちると、体力を3分の1失って屋上に戻る。', '巡視官、屋上班、狙撃手、ドローンが知っているのは、自分で見たことと無線で聞いたことだけ。視線を切れば、探し始める。', '難易度はやさしい、ふつう、難しいの3つ。変わるのは追手だけで、街と体は同じ。'] },
      { title: '必要なもの', list: ['最新版のChromeかEdgeが動くパソコン。街の描画にWebGPUを使います。', 'キーボードとマウス、またはコントローラー。ヘッドホン推奨。', '音声は英語。画面の文字と字幕は、日本語、英語、中国語の簡体字と繁体字。'] },
    ],
    start: 'FlowPKをプレイ', languages: '言語',
  },
  {
    lang: 'zh-Hans', path: '/zh-hans/', og: 'zh_CN', name: '简体中文',
    title: 'FlowPK：在浏览器里奔跑的第一人称跑酷惊悚游戏',
    description: '带着唯一一份名单，跑过白色城市的屋顶，而想把它夺回去的政府正在逼近。一款直接在浏览器中运行的第一人称跑酷惊悚游戏。',
    picture: '午后阳光下的阿尔瓦屋顶，奔跑者的视角。',
    lead: '下午两点，白色城市的屋顶上，你带着世上唯一一份名单。这种事，你很拿手。',
    parts: [
      { title: '为什么跑', text: ['内务总局以“维护”为名，关掉了阿尔瓦的电话。它要趁着这片安静，带走名单上的4,112个人。你在档案科工作过，胶片在你手里。它发不出去，只能靠人送。', '一架救援直升机正飞往城东的一处楼顶，飞行员只能停90秒。耳机里是一位退休的建筑检查员，城里的每一道楼梯她都认识。'] },
      { title: '怎么玩', list: ['奔跑、翻越、攀爬、悬挂、摆荡、下落。撑得住一个人的边缘，就撑得住你：窗台、管道、栏杆、脚手架。', '红色箭头指明方向，怎么走由你决定。没有体力条。致命的坠落会扣掉三分之一生命值，并让你回到屋顶。', '巡查员、屋顶小组、狙击手和无人机，只知道自己看见的和电台里听到的。甩开视线，他们就得搜索。', '简单、普通、困难三档只改变追捕，城市和你的身体不变。'] },
      { title: '需要什么', list: ['一台装有最新版 Chrome 或 Edge 的电脑。城市画面使用 WebGPU 绘制。', '键盘和鼠标，或手柄。建议戴上耳机。', '英语配音。界面和字幕有简体中文、繁体中文、英语和日语。'] },
    ],
    start: '开始玩 FlowPK', languages: '语言',
  },
  {
    lang: 'zh-Hant', path: '/zh-hant/', og: 'zh_TW', name: '繁體中文',
    title: 'FlowPK：在瀏覽器裡奔跑的第一人稱跑酷驚悚遊戲',
    description: '帶著唯一一份名單，跑過白色城市的屋頂，而想把它奪回去的政府正在逼近。一款直接在瀏覽器中執行的第一人稱跑酷驚悚遊戲。',
    picture: '午後陽光下的阿爾瓦屋頂，奔跑者的視角。',
    lead: '下午兩點，白色城市的屋頂上，你帶著世上唯一一份名單。這種事，你很拿手。',
    parts: [
      { title: '為什麼跑', text: ['內務總局以「維護」為名，關掉了阿爾瓦的電話。它要趁著這片安靜，帶走名單上的4,112個人。你在檔案科工作過，膠片在你手裡。它傳不出去，只能靠人送。', '一架救援直升機正飛往城東的一處樓頂，飛行員只能停90秒。耳機裡是一位退休的建築檢查員，城裡的每一道樓梯她都認識。'] },
      { title: '怎麼玩', list: ['奔跑、翻越、攀爬、懸掛、擺盪、下落。撐得住一個人的邊緣，就撐得住你：窗台、管道、欄杆、鷹架。', '紅色箭頭指明方向，怎麼走由你決定。沒有體力條。致命的墜落會扣掉三分之一生命值，並讓你回到屋頂。', '巡查員、屋頂小組、狙擊手和無人機，只知道自己看見的和無線電裡聽到的。甩開視線，他們就得搜索。', '簡單、普通、困難三級只改變追捕，城市和你的身體不變。'] },
      { title: '需要什麼', list: ['一台裝有最新版 Chrome 或 Edge 的電腦。城市畫面使用 WebGPU 繪製。', '鍵盤和滑鼠，或手把。建議戴上耳機。', '英語配音。介面和字幕有繁體中文、簡體中文、英語和日語。'] },
    ],
    start: '開始玩 FlowPK', languages: '語言',
  },
];

const text = (s) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');

const alternates = () => [...PAGES.map((p) => [p.lang, p.path]), ['x-default', '/']];

function head(p) {
  const url = address + p.path;
  const image = `${address}/${PICTURE.file}`;
  const meta = (key, name, content) => `<meta ${key}="${name}" content="${text(String(content))}" />`;
  const game = {
    '@context': 'https://schema.org', '@type': ['VideoGame', 'WebApplication'], name: 'FlowPK', url, description: p.description, image, inLanguage: PAGES.map((x) => x.lang),
    genre: ['Parkour', 'Thriller', 'Action'], applicationCategory: 'GameApplication', gamePlatform: 'Web browser', playMode: 'https://schema.org/SinglePlayer', operatingSystem: 'Windows, macOS, ChromeOS, Linux',
    browserRequirements: 'Requires JavaScript and WebGPU',
  };
  return [
    `<title>${text(p.title)}</title>`,
    meta('name', 'description', p.description),
    `<link rel="canonical" href="${url}" />`,
    ...alternates().map(([lang, path]) => `<link rel="alternate" hreflang="${lang}" href="${address}${path}" />`),
    meta('property', 'og:type', 'website'), meta('property', 'og:site_name', 'FlowPK'), meta('property', 'og:title', p.title), meta('property', 'og:description', p.description), meta('property', 'og:url', url),
    meta('property', 'og:image', image), meta('property', 'og:image:width', PICTURE.width), meta('property', 'og:image:height', PICTURE.height), meta('property', 'og:image:alt', p.picture),
    meta('property', 'og:locale', p.og), ...PAGES.filter((x) => x !== p).map((x) => meta('property', 'og:locale:alternate', x.og)),
    meta('name', 'twitter:card', 'summary_large_image'),
    '<link rel="icon" href="/favicon.ico" sizes="32x32" />', '<link rel="icon" href="/icon.svg" type="image/svg+xml" />', '<link rel="apple-touch-icon" href="/apple-touch-icon.png" />', '<link rel="manifest" href="/site.webmanifest" />',
    meta('name', 'theme-color', '#e8eaec'),
    `<script type="application/ld+json">${JSON.stringify(game).replaceAll('<', '\\u003c')}</script>`,
  ].join('\n    ');
}

function about(p) {
  const part = ({ title, text: lines = [], list = [] }) =>
    `<section><h2>${text(title)}</h2>${lines.map((l) => `<p>${text(l)}</p>`).join('')}${list.length ? `<ul>${list.map((l) => `<li>${text(l)}</li>`).join('')}</ul>` : ''}</section>`;
  const links = PAGES.map((x) => (x === p ? `<span aria-current="page">${x.name}</span>` : `<a href="${x.path}" hreflang="${x.lang}" lang="${x.lang}">${x.name}</a>`)).join(' ');
  return `<main id="about"><h1>FlowPK</h1><p class="lead">${text(p.lead)}</p>${p.parts.map(part).join('')}<nav aria-label="${text(p.languages)}">${links}</nav></main>`;
}

/** index.html in one language. */
export const pageFor = (html, p) =>
  html.replace('<html lang="en">', `<html lang="${p.lang}"${p.path === '/' ? '' : ` data-page="${p.lang}"`}>`).replace('<!-- head -->', () => head(p)).replace('<!-- about -->', () => about(p));

export const files = () => ({
  'robots.txt': `User-agent: *\nAllow: /\n\nSitemap: ${address}/sitemap.xml\n`,
  'sitemap.xml': `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${PAGES.map((p) => `  <url><loc>${address}${p.path}</loc>${alternates().map(([lang, path]) => `<xhtml:link rel="alternate" hreflang="${lang}" href="${address}${path}"/>`).join('')}</url>`).join('\n')}\n</urlset>\n`,
  'site.webmanifest': `${JSON.stringify({
    name: 'FlowPK', short_name: 'FlowPK', description: PAGES[0].description, lang: 'en', start_url: '/', scope: '/', display: 'fullscreen', orientation: 'landscape', background_color: '#e8eaec', theme_color: '#e8eaec', categories: ['games'],
    icons: [{ src: '/icon.svg', sizes: 'any', type: 'image/svg+xml' }, { src: '/icon-192.png', sizes: '192x192', type: 'image/png' }, { src: '/icon-512.png', sizes: '512x512', type: 'image/png' }, { src: '/icon-maskable.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' }],
  }, null, 1)}\n`,
  '404.html': `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><title>FlowPK: nothing here</title><body><h1>There is no roof here</h1><p><a href="/">${text(PAGES[0].start)}</a></p></body></html>\n`,
});

/** Content security policy and caching, in the format of Cloudflare's static assets. `scripts` and `styles` are the hashes of what stands inside the pages. */
export function headers(scripts, styles) {
  const quote = (list) => list.map((h) => `'${h}'`).join(' ');
  const policy = [
    "default-src 'none'",
    `script-src 'self' 'wasm-unsafe-eval' ${quote(scripts)}`, // mesh and texture decoders are WebAssembly
    `style-src 'self' ${quote(styles)}`,
    "img-src 'self' blob: data:", "font-src 'self'", "connect-src 'self' blob: data:", "media-src 'self' blob:",
    "worker-src 'self' blob:",
    "manifest-src 'self'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'",
  ].join('; ');
  const lines = [
    ['/*', [['Content-Security-Policy', policy], ['X-Content-Type-Options', 'nosniff'], ['Referrer-Policy', 'strict-origin-when-cross-origin'], ['Cross-Origin-Opener-Policy', 'same-origin'], ['Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=()']]],
    // Their names change with their content.
    ['/assets/*', [['! Cache-Control'], ['Cache-Control', 'public, max-age=31536000, immutable']]],
    // Only the texture decoder may build code from text, in its own worker, which can reach nothing.
    ['/assets/basis.worker.*', [['! Content-Security-Policy'], ['Content-Security-Policy', "default-src 'none'; script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'"]]],
    // Licences and pictures keep their names.
    ['/assets/*.txt', [['! Cache-Control'], ['Cache-Control', 'public, max-age=3600']]],
    ['/social.jpg', [['! Cache-Control'], ['Cache-Control', 'public, max-age=86400']]],
  ];
  return `${lines.map(([path, list]) => [path, ...list.map(([k, v]) => `  ${v === undefined ? k : `${k}: ${v}`}`)].join('\n')).join('\n')}\n`;
}
