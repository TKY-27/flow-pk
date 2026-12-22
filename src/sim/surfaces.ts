export type SurfaceClass =
  | 'plaster' | 'concrete' | 'gravel' | 'membrane' | 'bitumen' | 'asphalt' | 'stone' | 'tile' | 'sheet_metal'
  | 'steel' | 'wood' | 'carpet' | 'rubber' | 'glass' | 'fabric' | 'plastic' | 'soil' | 'brick' | 'foliage';

export interface SurfaceProps {
  class: SurfaceClass;
  /** Friction of a dry rubber sole. */
  sole: number;
  /** Friction of trousers and palms, which decides how far a slide goes. */
  cloth: number;
  /** How well a hand holds an edge of it, 0..1. */
  grip: number;
}

const CLASSES: Record<SurfaceClass, Omit<SurfaceProps, 'class'>> = {
  plaster: { sole: 0.9, cloth: 0.45, grip: 0.9 },
  concrete: { sole: 0.95, cloth: 0.5, grip: 1 },
  gravel: { sole: 0.62, cloth: 0.6, grip: 0.7 },
  membrane: { sole: 0.8, cloth: 0.35, grip: 0.8 },
  bitumen: { sole: 0.95, cloth: 0.6, grip: 0.9 },
  asphalt: { sole: 0.95, cloth: 0.6, grip: 0.9 },
  stone: { sole: 0.8, cloth: 0.4, grip: 0.9 },
  tile: { sole: 0.62, cloth: 0.28, grip: 0.7 },
  sheet_metal: { sole: 0.65, cloth: 0.25, grip: 0.75 },
  steel: { sole: 0.7, cloth: 0.27, grip: 0.95 },
  wood: { sole: 0.8, cloth: 0.38, grip: 0.95 },
  carpet: { sole: 0.9, cloth: 0.55, grip: 0.8 },
  rubber: { sole: 1, cloth: 0.65, grip: 0.95 },
  glass: { sole: 0.6, cloth: 0.24, grip: 0.6 },
  fabric: { sole: 0.6, cloth: 0.35, grip: 0.7 },
  plastic: { sole: 0.65, cloth: 0.3, grip: 0.75 },
  soil: { sole: 0.65, cloth: 0.55, grip: 0.5 },
  brick: { sole: 0.9, cloth: 0.55, grip: 0.95 },
  foliage: { sole: 0.5, cloth: 0.6, grip: 0.3 },
};

/** Surface ids are material ids from pipeline/materials.toml, in order. tests/sim/surfaces.test.ts keeps them aligned. */
export const SURFACE_CLASSES: readonly SurfaceClass[] = [
  'plaster', 'plaster', 'concrete', 'concrete', 'concrete', 'gravel', 'membrane', 'bitumen', 'concrete', 'asphalt',
  'stone', 'stone', 'tile', 'sheet_metal', 'sheet_metal', 'steel', 'steel', 'steel', 'steel', 'sheet_metal',
  'wood', 'wood', 'wood', 'stone', 'plaster', 'plaster', 'carpet', 'rubber', 'glass', 'glass',
  'fabric', 'plastic', 'soil', 'brick', 'glass', 'gravel', 'foliage', 'wood', 'tile', 'steel',
  'sheet_metal', 'rubber', 'sheet_metal', 'sheet_metal', 'fabric', 'foliage', 'wood',
];

const PROPS = SURFACE_CLASSES.map((c): SurfaceProps => ({ class: c, ...CLASSES[c] }));
const FALLBACK: SurfaceProps = { class: 'concrete', ...CLASSES.concrete };

export const surfaceProps = (id: number): SurfaceProps => PROPS[id] ?? FALLBACK;
