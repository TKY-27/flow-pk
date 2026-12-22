#!/usr/bin/env node
// PNG to KTX2 with mip maps.
//   node pipeline/characters/ktx2.mjs colour|data IN.png OUT.ktx2 [quality 1-255] [scale]
// colour: ETC1S, sRGB, small. data: UASTC with rate-distortion optimisation and Zstandard, for normals and roughness.
// The encoder is a build tool, not a dependency of the game:
//   mkdir -p vendor-eval/ktx2 && cd vendor-eval/ktx2 && npm init -y && npm i --ignore-scripts ktx2-encoder sharp
import { readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const home = fileURLToPath(new URL('../../vendor-eval/ktx2/', import.meta.url));
const require = createRequire(home);
const sharp = require('sharp');
const { encodeToKTX2 } = await import(pathToFileURL(`${home}node_modules/ktx2-encoder/dist/node/index.js`));

const [kind, input, output, quality = '160', scale = '1'] = process.argv.slice(2);
if (!['colour', 'data'].includes(kind) || !output) throw new Error('usage: ktx2.mjs colour|data IN.png OUT.ktx2 [quality] [scale]');

const imageDecoder = async (buffer) => {
  let image = sharp(buffer);
  const meta = await image.metadata();
  if (scale !== '1') image = image.resize(Math.round((meta.width * scale) / 4) * 4, Math.round((meta.height * scale) / 4) * 4, { kernel: 'lanczos3' });
  const { data, info } = await image.ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  return { width: info.width, height: info.height, data: new Uint8Array(data) };
};
const colour = kind === 'colour';
const bytes = await encodeToKTX2(new Uint8Array(await readFile(input)), {
  imageDecoder,
  generateMipmap: true,
  isUASTC: !colour,
  isPerceptual: colour,
  isSetKTX2SRGBTransferFunc: colour,
  ...(colour ? { qualityLevel: Number(quality), compressionLevel: 2 } : { needSupercompression: true, enableRDO: true, rdoQualityLevel: Number(quality) / 100, uastcLDRQualityLevel: 1 }),
  outputBufferSize: 48 * 1024 * 1024,
});
await writeFile(output, bytes);
console.log(output, (bytes.length / 1e6).toFixed(2), 'MB');
