// Vite plugin. In a production build it takes the place of the copy of public/: test data stays behind, every file of
// public/assets gets its hash into its name, levels of the
// city and collision meshes get their own formats, and what hosts do not compress on the way (.glb, .bin, large .json) is stored as .gz.
// `virtual:assets` tells the game the new names. In development and in tests the list is empty and names stay as they are.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { promisify } from 'node:util';
import { KTX2Loader } from 'three/examples/jsm/loaders/KTX2Loader.js';
import { gzip } from 'node:zlib';
import { packSolid } from '../../src/world/solid-file.ts';
import { storeLevel, VERSION } from './level.mjs';
import { files as pageFiles, headers, PAGES, pageFor } from './pages.mjs';

const zip = promisify(gzip);
/** Worlds of test scenes, and objects of src/props that no scene of the game uses. Take one off the list when you load it. */
const STAYS = /^assets\/(block|world-stub)\/|^assets\/hero\/(bodyradio|canister|column|cuffs|grille|holster|van)\.|(^|\/)\.DS_Store$|\.map$/;
/** The texture decoder of three.js as `KTX2Loader.init` puts it together, but as a file: it needs a policy that the page must not have. */
function basisWorker(root) {
  const work = KTX2Loader.BasisWorker.toString();
  const names = ['EngineFormat', 'EngineType', 'TranscoderFormat', 'BasisFormat'].map((n) => `let _${n} = ${JSON.stringify(KTX2Loader[n])};`);
  return [...names, readFileSync(join(root, 'node_modules/three/examples/jsm/libs/basis/basis_transcoder.js'), 'utf8'), work.slice(work.indexOf('{') + 1, work.lastIndexOf('}'))].join('\n');
}
/** Pages link to these by name. */
const NAMED = /\.txt$/;
/** Small files that everything else waits for: asked for by the page itself, where the browser can run the game. */
const FIRST = ['world/course.json', 'world/world.json', 'world/light.json', 'sky/sky.json', 'textures/materials.json', 'audio/manifest.json', 'sky/aerial.bin', 'sky/sky.bin'];
const LIMIT = 25 * 1048576;

export function releaseAssets() {
  let root = '';
  let build = false;
  /** Path as the source writes it, without the leading `/assets/` → path in the build. */
  let names = null;
  const files = [];

  async function collect() {
    names = {};
    const dir = join(root, 'public');
    // Compressed files are kept by the hash of their content, so only what changed is compressed again.
    const cache = join(root, 'node_modules/.cache/flowpk-gz');
    mkdirSync(cache, { recursive: true });
    const compress = async (source, hash, from) => {
      const kept = join(cache, hash);
      if (existsSync(kept)) return readFileSync(kept);
      const small = await zip(from === undefined ? source : await storeLevel(source, from), { level: 9 });
      writeFileSync(`${kept}.${process.pid}`, small);
      renameSync(`${kept}.${process.pid}`, kept);
      return small;
    };
    const { chunks, props } = JSON.parse(readFileSync(join(dir, 'assets/world/world.json')));
    const solid = new Set([...chunks, ...Object.values(props)].flatMap((c) => (c.collision ? [`assets/world/${c.collision}`] : [])));
    const distance = new Map(chunks.flatMap((c) => c.lods.map((l) => [`assets/world/${l.file}`, l.distance])));
    const take = async (path) => {
      let source = readFileSync(join(dir, path));
      if (!path.startsWith('assets/') || NAMED.test(path)) return void files.push({ fileName: path, source });
      const hash = createHash('sha256').update(source).digest('hex');
      let fileName = path.replace(/(\.\w+)$/, `.${hash.slice(0, 10)}$1`);
      if (/\.(glb|bin|json)$/.test(path) && (source.length > 4096 || distance.has(path) || solid.has(path))) {
        const from = distance.get(path);
        const small = await compress(solid.has(path) ? packSolid(source) : source, solid.has(path) ? `${hash}-solid1` : from === undefined ? hash : `${hash}-${VERSION}-${from}`, from);
        if (from !== undefined || solid.has(path) || small.length < source.length * 0.95) [source, fileName] = [small, `${fileName}.gz`];
      }
      if (source.length > LIMIT) throw new Error(`${path} is larger than the 25 MiB a host takes for one file`);
      files.push({ fileName, source });
      names[path.slice(7)] = fileName.slice(7);
    };
    const worker = basisWorker(root);
    names['basis.worker.js'] = `basis.worker.${createHash('sha256').update(worker).digest('hex').slice(0, 10)}.js`;
    files.push({ fileName: `assets/${names['basis.worker.js']}`, source: worker });
    const paths = readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => relative(dir, join(e.parentPath, e.name))).filter((p) => !STAYS.test(p));
    // Three at once: the machine is shared.
    await Promise.all([0, 1, 2].map(async () => {
      for (let p = paths.pop(); p; p = paths.pop()) await take(p);
    }));
  }
  /** Fonts and pictures that style sheets and the page name directly. */
  const rename = (text) => text.replace(/\/assets\/([\w./-]+\.(?:woff2|avif|svg|jpg|png))/g, (all, path) => (names[path] ? `/assets/${names[path]}` : all));

  return {
    name: 'flowpk-release-assets',
    config: () => ({ build: { copyPublicDir: false } }),
    configResolved(c) {
      root = c.root;
      build = c.command === 'build' && !process.env.VITEST;
    },
    async buildStart() {
      if (build && !names) await collect();
    },
    // Development shows the English page, words and all.
    transformIndexHtml: { order: 'pre', handler: (html) => (build ? html : pageFor(html, PAGES[0])) },
    resolveId: (id) => (id === 'virtual:assets' ? '\0virtual:assets' : undefined),
    load(id) {
      // A string is parsed several times faster than a literal of this size.
      if (id === '\0virtual:assets') return `export default JSON.parse(${JSON.stringify(JSON.stringify(build ? names : {}))});`;
    },
    generateBundle: {
      order: 'post',
      handler(_, bundle) {
        for (const f of files) this.emitFile({ type: 'asset', ...f });
        for (const f of Object.values(bundle)) if (f.type === 'asset' && /\.(css|html)$/.test(f.fileName)) f.source = rename(String(f.source));
        const page = bundle['index.html'];
        const game = Object.values(bundle).find((f) => f.type === 'chunk' && f.facadeModuleId?.endsWith('/src/scenes/game.ts'));
        const first = [['script', `/${game.fileName}`], ...FIRST.map((n) => ['fetch', `/assets/${names[n]}`])];
        const html = String(page.source).replace('</head>', () => `<script>if(navigator.gpu)for(const[a,u]of${JSON.stringify(first)}){const l=document.createElement("link");l.rel=a=="script"?"modulepreload":"preload";if(a=="fetch")l.as=a;l.crossOrigin="";l.href=u;document.head.append(l)}</script></head>`);
        // The policy names what may stand inside a page by its hash. Data for search engines is not run and needs none.
        const inside = (tag) => [...html.matchAll(new RegExp(`<${tag}>([^]*?)</${tag}>`, 'g'))].map((m) => `sha256-${createHash('sha256').update(m[1]).digest('base64')}`);
        const emit = (fileName, source) => this.emitFile({ type: 'asset', fileName, source });
        for (const p of PAGES) {
          if (p.path === '/') page.source = pageFor(html, p);
          else emit(`${p.path.slice(1)}index.html`, pageFor(html, p));
        }
        for (const [name, source] of Object.entries(pageFiles())) emit(name, source);
        emit('_headers', headers(inside('script'), inside('style')));
      },
    },
  };
}
