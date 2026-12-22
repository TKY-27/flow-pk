import { afterEach, expect, it, vi } from 'vitest';
import { fetchFile } from '../../src/core/file';

afterEach(() => vi.unstubAllGlobals());
const answers = (...list: (Response | Error)[]) => {
  const f = vi.fn(async () => {
    const next = list.shift()!;
    if (next instanceof Error) throw next;
    return next;
  });
  vi.stubGlobal('fetch', f);
  return f;
};

it('tries again when the line drops, but not for a file that is not there', async () => {
  const dropped = answers(new TypeError('network'), new Response('', { status: 503 }), new Response('here'));
  expect(await (await fetchFile('/a.bin', [1, 1])).text()).toBe('here');
  expect(dropped).toHaveBeenCalledTimes(3);
  const missing = answers(new Response('', { status: 404 }));
  await expect(fetchFile('/a.bin', [1, 1])).rejects.toThrow('/a.bin is missing (HTTP 404)');
  expect(missing).toHaveBeenCalledTimes(1);
});

it('says so when it gives up', async () => {
  answers(new TypeError('network'), new TypeError('network'));
  await expect(fetchFile('/a.bin', [1])).rejects.toThrow('fetch of /a.bin failed: network');
});

it('unpacks what the release packed', async () => {
  const packed = new Response('levels').body!.pipeThrough(new CompressionStream('gzip'));
  answers(new Response(packed, { headers: { 'content-type': 'application/gzip' } }));
  expect(await (await fetchFile('/a.bin.gz', [])).text()).toBe('levels');
});
