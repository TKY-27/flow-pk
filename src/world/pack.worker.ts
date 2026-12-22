/** Fetches, decodes and packs one level of a chunk or of a prop away from the main thread. */
import { Matrix4, type Mesh, Vector3 } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { fetchAsset } from '../core/fetch';
import { instanceMatrix, pack, type Packed, place, type Triple } from '../render/pack';

export interface Job {
  id: number;
  url: string;
  lightmap: number;
  anchor: Triple;
  /** Copies to make of a prop. Null for a chunk, which stands where it is. */
  instances: { pos: Triple; yaw?: number; tilt?: [number, number]; scale?: number; rand?: number }[] | null;
}
export type Done = { id: number; parts: Packed[] } | { id: number; error: string };

const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

async function work({ url, lightmap, anchor, instances }: Job): Promise<Packed[]> {
  const gltf = await loader.parseAsync(await (await fetchAsset(url)).arrayBuffer(), '');
  gltf.scene.updateMatrixWorld(true);
  const parts: Packed[] = [];
  gltf.scene.traverse((o) => {
    if (!('isMesh' in o)) return;
    const { geometry } = o as Mesh;
    if (!instances) parts.push(pack(geometry, new Matrix4().copy(o.matrixWorld), lightmap, 0, 0, new Vector3(...anchor), 0, 65535));
    else {
      const local = pack(geometry, o.matrixWorld, 0, 0, 0, new Vector3(), 0, 65535);
      for (const it of instances) parts.push(place(local, instanceMatrix(it), it.rand, 0, 0));
    }
  });
  return parts;
}

self.onmessage = ({ data }: MessageEvent<Job>): void => {
  work(data).then(
    (parts) => self.postMessage({ id: data.id, parts } satisfies Done, { transfer: parts.flatMap((p) => [p.vertices, p.indices.buffer as ArrayBuffer, p.clusters]) }),
    (error: unknown) => self.postMessage({ id: data.id, error: error instanceof Error ? error.message : String(error) } satisfies Done),
  );
};
