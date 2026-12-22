#!/usr/bin/env node
// Draws what browsers, phones and messages show of the game, into public/. Run it when the wordmark or the look of the city changes.
//   node tools/release/pictures.mjs                      icons, from the letters of the wordmark in index.html
//   node tools/release/pictures.mjs --frame FILE.png     also the picture for links, from a frame of the game without interface
import { readFile, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = new URL('../../public/', import.meta.url).pathname;
const page = await readFile(new URL('../../index.html', import.meta.url), 'utf8');
const [f, , , p, , ...rest] = [...page.matchAll(/<symbol id="logo"[^]*?<\/symbol>/g)][0][0].matchAll(/<path[^>]* d="([^"]+)"/g).map((m) => m[1]).toArray();
if (!f || !p || rest.length) throw new Error('The wordmark in index.html is not the five paths this knows');
const letterF = f.split('Z')[0] + 'Z'; // the first path is F and l

/** F stands on one roof, P has landed on a lower one, under the mark of the place to go to. */
const icon = (scale = 1.7) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><path fill="#e8eaec" d="M0 0h512v512H0z"/><g transform="translate(${256 - 101 * scale} ${256 - 97 * scale}) scale(${scale})"><path fill="#12181c" d="${letterF}"/><path fill="#12181c" fill-rule="evenodd" transform="translate(-350)" d="${p}"/><path fill="#e4002b" d="M133 3h36l-18 31z"/></g></svg>`;

const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
  const draw = async (html, width, height, type = 'png') => {
    const tab = await browser.newPage({ viewport: { width, height } });
    await tab.setContent(`<style>*{margin:0}body{width:${width}px;height:${height}px;overflow:hidden}svg{display:block}</style>${html}`);
    await tab.evaluate(() => Promise.all([...document.images].map((i) => i.decode())));
    const shot = await tab.screenshot({ type, ...(type === 'jpeg' && { quality: 86 }) });
    await tab.close();
    return shot;
  };
  const sized = (px, scale) => draw(icon(scale).replace('<svg ', `<svg width="${px}" height="${px}" `), px, px);
  await writeFile(`${out}icon.svg`, `${icon()}\n`);
  // Phones cut circles out of the last one, so its letters stay inside the middle 80 %.
  for (const [name, px, scale] of [['apple-touch-icon', 180], ['icon-192', 192], ['icon-512', 512], ['icon-maskable', 512, 1.35]]) await writeFile(`${out}${name}.png`, await sized(px, scale));
  const small = await sized(32, 2.1);
  const head = Buffer.alloc(22);
  [[2, 1], [4, 1], [10, 1], [12, 32]].forEach(([at, v]) => head.writeUInt16LE(v, at));
  head.writeUInt8(32, 6);
  head.writeUInt8(32, 7);
  head.writeUInt32LE(small.length, 14);
  head.writeUInt32LE(22, 18);
  await writeFile(`${out}favicon.ico`, Buffer.concat([head, small]));

  if (args.frame) {
    const frame = `data:image/png;base64,${(await readFile(args.frame)).toString('base64')}`;
    const logo = page.match(/<symbol id="logo"[^]*?<\/symbol>/)[0];
    // The wordmark stands on the sheet of the menu, as on the title.
    await writeFile(`${out}social.jpg`, await draw(`<img src="${frame}" style="position:absolute;right:0;top:0;width:100%;height:100%;object-fit:cover"><div style="position:absolute;left:0;top:0;width:400px;height:630px;background:#e8eaec"></div><svg style="position:absolute;left:50px;top:226px" width="300" viewBox="0 0 694 194" fill="#12181c">${logo}<use href="#logo"/></svg><div style="position:absolute;left:0;top:352px;width:470px;height:5px;background:#12181c"></div><svg style="position:absolute;left:434px;top:329px" width="26" height="23" viewBox="0 0 16 14"><path fill="#e4002b" d="M0 0h16L8 14z"/></svg>`, 1200, 630, 'jpeg'));
  }
} finally {
  await browser.close();
}
