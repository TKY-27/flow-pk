import * as THREE from 'three/webgpu';
import type { AppScene } from '../core/app';
import { Rng } from '../core/rng';

/** Harness smoke test: a few boxes, no pipeline assets. */
const scene: AppScene = {
  async init(app) {
    app.scene.background = new THREE.Color(0x5b8fc7);
    app.scene.add(new THREE.HemisphereLight(0xbfd8ff, 0x8a8578, 2));
    const sun = new THREE.DirectionalLight(0xfff2e0, 4);
    sun.position.set(-3, 5, 4);
    app.scene.add(sun);
    const rng = new Rng(1);
    const material = new THREE.MeshStandardNodeMaterial({ color: 0xc8c8c4, roughness: 0.8 });
    for (let i = 0; i < 120; i++) {
      const h = rng.range(1, 9);
      const box = new THREE.Mesh(new THREE.BoxGeometry(3, h, 3), material);
      box.position.set(rng.range(-30, 30), h / 2, rng.range(-60, 0));
      app.scene.add(box);
    }
    app.camera.position.set(0, 6, 14);
  },
  views: () => [{ name: 'front', pos: [0, 6, 14], yaw: 0, pitch: -0.1 }],
  randomViews: (count, seed) => {
    const rng = new Rng(seed);
    return Array.from({ length: count }, () => ({
      pos: [rng.range(-25, 25), 11, rng.range(-50, 10)] as [number, number, number],
      yaw: rng.range(-Math.PI, Math.PI),
      pitch: rng.range(-0.5, 0.2),
    }));
  },
};

export default scene;
