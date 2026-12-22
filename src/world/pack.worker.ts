/** Fetches, decodes and packs one level of a chunk or of a prop away from the main thread. */
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { fetchFile } from '../core/file';
import { packFile, type Packed, type Triple } from '../render/pack';
import { packLevel } from './level';
import { decodeLevel, isLevel } from './mesh-file';

export interface Job {
  id: number;
  url: string;
  anchor: Triple;
}
export type Done = { id: number; packed: Packed } | { id: number; error: string };

const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

self.onmessage = ({ data: { id, url, anchor } }: MessageEvent<Job>): void => {
  fetchFile(url).then((r) => r.arrayBuffer()).then((bytes) => (isLevel(bytes) ? packLevel(decodeLevel(bytes), anchor) : packFile(loader, bytes, anchor))).then(
    (packed) => self.postMessage({ id, packed } satisfies Done, { transfer: [packed.vertices.buffer, packed.indices.buffer, packed.clusters] }),
    (error: unknown) => self.postMessage({ id, error: error instanceof Error ? error.message : String(error) } satisfies Done),
  );
};
