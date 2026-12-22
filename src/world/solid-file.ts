/**
 * How a release stores a collision mesh: coordinates as whole numbers on the exporter's grid, vertices in the order of their first use,
 * differences instead of values, one byte plane after another. With gzip a fifth of the export, and every bit of it comes back, which
 * replays depend on. tools/release/assets.mjs packs, collision.worker.ts unpacks.
 *
 * The export: two words of header, vertices, triangles, then positions (f32), indices (u32) and a surface per triangle (u8).
 */
const MAGIC = 0x31504346; // FCP1
/** Steps per metre of the exporter's grid. */
const GRID = 8192;
const HEAD = 16;

export function packSolid(file: Uint8Array): Uint8Array {
  const data = new Uint8Array(file).buffer;
  const head = new Uint32Array(data, 0, 4);
  const [vertices, triangles] = [head[2]!, head[3]!];
  const positions = new Float32Array(data, HEAD, vertices * 3);
  const indices = new Uint32Array(data, HEAD + vertices * 12, triangles * 3);
  const surfaces = new Uint8Array(data, HEAD + vertices * 12 + triangles * 12, triangles);

  const to = new Int32Array(vertices).fill(-1);
  const order: number[] = [];
  const parts: Uint8Array[] = [];
  const planes = (n: number, value: (i: number) => number): void => {
    const all = Uint32Array.from({ length: n }, (_, i) => value(i));
    const most = all.reduce((m, v) => Math.max(m, v), 0);
    const many = most < 1 << 8 ? 1 : most < 1 << 16 ? 2 : most < 1 << 24 ? 3 : 4;
    parts.push(Uint8Array.of(many));
    for (let k = 0; k < many; k++) parts.push(Uint8Array.from(all, (v) => (v >>> (8 * k)) & 255));
  };
  const signed = (d: number): number => ((d << 1) ^ (d >> 31)) >>> 0;
  const codes = Uint32Array.from(indices, (v) => {
    const fresh = to[v]! < 0;
    if (fresh) to[v] = order.push(v) - 1;
    return fresh ? 0 : order.length - to[v]!;
  });
  planes(codes.length, (i) => codes[i]!);
  for (let k = 0; k < 3; k++) {
    const at = (n: number): number => {
      const x = positions[order[n]! * 3 + k]!;
      const q = Math.round(x * GRID);
      if (Math.fround(q / GRID) !== x) throw new Error('A collision mesh lies off the grid of the exporter');
      return q;
    };
    planes(order.length, (n) => signed(at(n) - (n ? at(n - 1) : 0)));
  }
  planes(triangles, (n) => signed(surfaces[n]! - (n ? surfaces[n - 1]! : 0)));

  const out = new Uint8Array(20 + parts.reduce((n, p) => n + p.length, 0));
  new Uint32Array(out.buffer, 0, 5).set([MAGIC, head[0]!, head[1]!, order.length, triangles]);
  let at = 20;
  for (const p of parts) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

/** The file of the export again, whether or not it was packed. */
export function unpackSolid(bytes: ArrayBuffer): ArrayBuffer {
  if (bytes.byteLength < 20) return bytes;
  const head = new Uint32Array(bytes, 0, 5);
  if (head[0] !== MAGIC) return bytes;
  const [, a, b, vertices, triangles] = head as unknown as [number, number, number, number, number];
  const data = new Uint8Array(bytes);
  const out = new ArrayBuffer(HEAD + vertices * 12 + triangles * 13);
  new Uint32Array(out, 0, 4).set([a, b, vertices, triangles]);
  const positions = new Float32Array(out, HEAD, vertices * 3);
  const indices = new Uint32Array(out, HEAD + vertices * 12, triangles * 3);
  const surfaces = new Uint8Array(out, HEAD + vertices * 12 + triangles * 12, triangles);
  let from = 20;
  const planes = (n: number, put: (i: number, v: number) => void): void => {
    const many = data[from++]!;
    if (from + many * n > data.length) throw new Error('A collision file is cut short');
    for (let i = 0; i < n; i++) {
      let v = 0;
      for (let k = 0; k < many; k++) v |= data[from + k * n + i]! << (8 * k);
      put(i, v >>> 0);
    }
    from += many * n;
  };
  let next = 0;
  planes(triangles * 3, (i, code) => (indices[i] = code === 0 ? next++ : next - code));
  let last = 0;
  const follow = (z: number): number => (last += (z >>> 1) ^ -(z & 1));
  for (let k = 0; k < 3; k++) {
    last = 0;
    planes(vertices, (n, z) => (positions[n * 3 + k] = follow(z) / GRID));
  }
  last = 0;
  planes(triangles, (n, z) => (surfaces[n] = follow(z)));
  return out;
}
