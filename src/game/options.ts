import type { AudioSettings } from '../audio';
import { ACTION_CAMERA, type Optics, QUALITY, type Quality } from '../render/renderer';
import { HEAD, type HeadProfile } from '../sim/contract';
import { prefersReducedMotion, type Settings } from '../ui/settings';

export type Level = keyof typeof QUALITY;

/**
 * What `auto` means on this machine, decided once per start. Memory and cores are all a browser tells; the renderer's
 * own scaling does the rest.
 */
export function pickQuality(adapter: { vendor?: string; architecture?: string } | null, pixels: number): Level {
  const memory = (navigator as { deviceMemory?: number }).deviceMemory ?? 8;
  if (memory < 8) return 'low';
  // Integrated graphics of the older kind announce themselves by vendor. Apple and discrete chips start high.
  if (adapter?.vendor === 'intel') return /xe|arc/i.test(adapter.architecture ?? '') ? 'medium' : 'low';
  return navigator.hardwareConcurrency < 8 || pixels > 4e6 ? 'medium' : 'high';
}

export function qualityOf(s: Settings, auto: Level): Quality {
  const q = QUALITY[s.quality === 'auto' ? auto : s.quality];
  return { ...q, minScale: s.dynamicResolution ? Math.min(q.minScale, q.scale * 0.75) : q.scale };
}

export function opticsOf(s: Settings): Optics {
  const still = prefersReducedMotion(s);
  return { ...ACTION_CAMERA, shutter: still ? 0 : s.motionBlur / 8000, exposureBias: s.exposure };
}

/** The setting is the angle seen across a 16:9 picture, lens included. The renderer wants the vertical one at its centre. */
export function verticalFov(degrees: number, distortion: number): number {
  const edge = 16 / 9;
  const centre = (Math.tan((degrees * Math.PI) / 360) * (1 - distortion * edge * edge)) / edge;
  return (Math.atan(centre / (1 - distortion)) * 360) / Math.PI;
}

export function headOf(s: Settings): HeadProfile {
  return prefersReducedMotion(s) && s.headMotion === 'comfortable' ? HEAD.motion_safe : HEAD[s.headMotion === 'safe' ? 'motion_safe' : s.headMotion];
}

/** 0..2: 1 is as designed. */
export const shakeOf = (s: Settings): number => (prefersReducedMotion(s) ? 0 : s.cameraShake / 50);

export function audioOf(s: Settings): Partial<AudioSettings> {
  return { master: s.master / 100, voice: s.voice / 100, effects: s.effects / 100, ambience: s.ambience / 100, music: s.music / 100, ui: s.interface / 100, output: s.output };
}
