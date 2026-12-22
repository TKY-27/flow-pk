/** Fetches an asset and says which one is missing. Vite answers unknown paths with the page itself, so HTML counts as missing. */
export async function fetchAsset(url: string): Promise<Response> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} is missing (HTTP ${r.status})`);
  if (r.headers.get('content-type')?.includes('text/html')) throw new Error(`${url} is missing (the server answered with a web page)`);
  return r;
}
