/** Waits before another try, milliseconds. A line that drops for a moment must not end a run. */
const AGAIN = [400, 1500, 4000];

/**
 * Fetches a file and says which one is missing. Vite answers unknown paths with the page itself, so HTML counts as missing.
 * Files ending in .gz are unpacked here, because hosts do not compress binary files on the way.
 */
export async function fetchFile(url: string, waits: readonly number[] = AGAIN): Promise<Response> {
  let r: Response | null = null;
  let error: unknown;
  for (let i = 0; i <= waits.length; i++) {
    if (i > 0) await new Promise((done) => setTimeout(done, waits[i - 1]));
    try {
      r = await fetch(url);
      if (r.status < 500 && r.status !== 429) break;
    } catch (e) {
      error = e;
    }
  }
  if (!r) throw new Error(`fetch of ${url} failed: ${error instanceof Error ? error.message : String(error)}`);
  if (!r.ok) throw new Error(`${url} is missing (HTTP ${r.status})`);
  if (r.headers.get('content-type')?.includes('text/html')) throw new Error(`${url} is missing (the server answered with a web page)`);
  return url.endsWith('.gz') ? new Response(r.body!.pipeThrough(new DecompressionStream('gzip'))) : r;
}
