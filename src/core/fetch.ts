/** Fetches an asset and says which one is missing. Vite answers unknown paths with the page itself, so HTML counts as missing. */
export async function fetchAsset(url: string): Promise<Response> {
  // tools/play/dist.mjs stores these compressed, because hosts do not compress binary files on the way.
  const packed = import.meta.env.PROD && /^\/assets\/(world|sky)\/.*\.(glb|bin|json)$/.test(url);
  const r = await fetch(packed ? `${url}.gz` : url);
  if (!r.ok) throw new Error(`${url} is missing (HTTP ${r.status})`);
  if (r.headers.get('content-type')?.includes('text/html')) throw new Error(`${url} is missing (the server answered with a web page)`);
  return packed ? new Response(r.body!.pipeThrough(new DecompressionStream('gzip'))) : r;
}
