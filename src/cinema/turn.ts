/**
 * The turn, over live play. The flying belongs to src/game/helicopter.ts and the marker to the hunt; this shows what the
 * rifle does: a red dot that finds the glass, holds, and slides off along the belly when the machine rolls away.
 */
import * as THREE from 'three/webgpu';
import { BREAK_OFF } from '../game/helicopter';
import type { Overlay, Set } from '../game/stage';
import { along, type Path, alongPath } from './operator';

/** Seconds from the start of the scene until the dot is gone. */
const GONE = BREAK_OFF + 1.1;
/** In the space of the machine: over the nose onto the pilot's glass, then under him and off the tail boom. */
const WAY: Path = [
  [-0.6, { x: 0.2, y: 0.95, z: -2.35 }], [0, { x: 0.38, y: 1.62, z: -2.02 }], [BREAK_OFF + 0.15, { x: 0.34, y: 1.66, z: -2.0 }],
  [BREAK_OFF + 0.6, { x: 0.3, y: 0.6, z: -1.5 }], [GONE, { x: 0.1, y: 0.9, z: 3.4 }],
];

export function turn(): Overlay {
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.5, 12, 8), new THREE.MeshStandardNodeMaterial({ color: 0x000000, emissive: 0xff1408, emissiveIntensity: 7, roughness: 1 }));
  dot.castShadow = false;
  /** Time in the scene at which the laser came on. */
  let lit: number | null = null;
  let now = 0;
  return {
    seconds: GONE + 1,
    cue: (name) => {
      if (name === 'marksman.lases_helicopter') lit = now;
    },
    frame: (t, _dt, set: Set) => {
      now = t;
      const { heli, camera } = set;
      if (!heli) return;
      if (dot.parent !== heli.group) heli.group.add(dot);
      dot.visible = lit !== null && t < GONE;
      if (lit === null) return;
      const p = alongPath(WAY, t < BREAK_OFF ? Math.min(0, t - lit - 0.6) : t);
      // A rifle on a rest three hundred metres away: the dot is never still on the glass.
      const shake = 0.05 + 0.1 * along([[0, 1], [1.5, 0]], t - lit);
      dot.position.set(p.x + shake * Math.sin(t * 5.1) * Math.cos(t * 1.7), p.y + shake * Math.sin(t * 4.3 + 1), p.z);
      // Glass scatters it. Far away it is a spark of about three pixels, whatever its size.
      const far = camera.position.distanceTo(heli.group.position);
      dot.scale.setScalar(Math.max(0.05, far * 0.0028) * (0.8 + 0.2 * Math.sin(t * 47)));
    },
    finish: () => dot.removeFromParent(),
  };
}
