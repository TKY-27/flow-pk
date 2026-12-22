/** Filled by tools/release/assets.mjs: path under /assets/ in the source → path in the release. Empty in development. */
declare module 'virtual:assets' {
  const names: Readonly<Record<string, string>>;
  export default names;
}
declare module '*/tools/release/assets.mjs' {
  export function releaseAssets(): import('vite').Plugin;
}
declare module '*/tools/release/level.mjs' {
  export function storeLevel(file: Buffer, distance: number): Promise<Buffer>;
}
