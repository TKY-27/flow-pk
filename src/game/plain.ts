/** Short plain versions of the scenes, so that a run is complete. The cinema track replaces them through `SEQUENCES`. */
import * as THREE from 'three/webgpu';
import { NO_INPUT } from '../sim/contract';
import { SEQUENCES, type Sequence } from './stage';

/** Shot 9 of the script: the runner's eyes on the roof, the pilot station of the story told in three lines, then control. */
const intro = (): Sequence => ({
  seconds: null,
  live: true,
  start(set) {
    const yaw = set.run?.options.course.yaw ?? 0;
    set.drive(() => ({ ...NO_INPUT, yaw, pitch: -0.06 }));
    set.dialogue('intro', 'intro.11');
  },
  cue(name, set) {
    if (name === 'control') set.end();
  },
  finish: (set) => set.drive(null),
});

const eye = new THREE.Vector3();
const target = new THREE.Vector3();

/** The cabin door, looking back at the city while it falls away. */
const extraction = (): Sequence => ({
  seconds: null,
  live: true,
  start: (set) => set.dialogue('extraction'),
  frame(t, _dt, { run, camera }) {
    if (!run) return false;
    const h = run.after.helicopter;
    const { x, y, z } = h.position;
    // Seated on the left side, half a metre in from the open door.
    eye.set(-0.72, 1.62, -0.1).applyEuler(new THREE.Euler(h.pitch, h.yaw, -h.roll, 'YXZ'));
    camera.position.set(x + eye.x, y + eye.y, z + eye.z);
    const city = run.options.course.sites[0]!.at;
    target.set(city.x, city.y + Math.min(20, t), city.z);
    camera.up.set(0, 1, 0);
    camera.lookAt(target);
    camera.rotation.z += h.roll * 0.5;
    return true;
  },
  cue(name, set) {
    if (name === 'cut_to_black') set.end();
  },
});

SEQUENCES.intro ??= intro;
SEQUENCES.extraction ??= extraction;
