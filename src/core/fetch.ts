import names from 'virtual:assets';
import { fetchFile } from './file';

/** The address of a file of public/assets. A release has the hash of its content in the name; see tools/release/assets.mjs. */
export function assetUrl(url: string): string {
  const name = url.startsWith('/assets/') ? names[url.slice(8)] : undefined;
  return name ? `/assets/${name}` : url;
}

/** Fetches a file of public/assets by the name it has in the source. */
export const fetchAsset = (url: string): Promise<Response> => fetchFile(assetUrl(url));
