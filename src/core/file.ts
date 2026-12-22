/**
 * Fetches a file and says which one is missing. Vite answers unknown paths with the page itself, so HTML counts as missing.
 * Files ending in .gz are unpacked here, because hosts do not compress binary files on the way.
 */
export async function fetchFile(url: string): Promise<Response> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} is missing (HTTP ${r.status})`);
  if (r.headers.get('content-type')?.includes('text/html')) throw new Error(`${url} is missing (the server answered with a web page)`);
  return url.endsWith('.gz') ? new Response(r.body!.pipeThrough(new DecompressionStream('gzip'))) : r;
}
