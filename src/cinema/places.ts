/**
 * Where the films are shot. `places` in world.json wins, so that the city can move them; until a place is exported, a
 * stand-in from the finished slice is used. Runtime space, yaw in radians: 0 looks north, positive turns left.
 */
import type { V3 } from '../sim/vec';

export interface Place {
  /** Ground under the feet, or the thing itself where the comment says so. */
  pos: V3;
  yaw: number;
}

const p = (x: number, y: number, z: number, yaw = 0): Place => ({ pos: { x, y, z }, yaw });
const WEST = Math.PI / 2;
const EAST = -Math.PI / 2;

export const PLACES = {
  /** Shot 1. A point on a sunlit wall that faces west, 1.5 m under its parapet. `yaw` is the way the wall faces. */
  wall: p(427.5, 22.95, -291, WEST),
  /** Shot 2. The middle one of three tables in front of the cafe, and an eye above it on the metro deck. */
  cisterna_table: p(461.2, 8.3, -327.4, EAST),
  cisterna_high: p(465.6, 17.4, -334.2),
  /** Shot 3. The threshold of the house door. `yaw` is the way the door faces. */
  amoras_door: p(386, 5.9, -199.6, WEST),
  /** Shot 4. The deck of the metro over the avenue, and the head of the line of coaches. `yaw` looks along them. */
  coaches_view: p(752.3, 16.6, -344.4, 0),
  coaches: p(755.2, 8.66, -380, 0),
  /** Shot 5. In front of the archive window; `yaw` looks out of it. */
  annex_drawer: p(89, 28.48, -400.95, Math.PI),
  boiler_flue: p(90.4, 33.2, -380),
  /** Shots 6 to 8. */
  annex_stair_foot: p(87.3, 28.48, -406.2, 0),
  annex_landing: p(88.7, 32.52, -406.5, 0),
  /** Shot 9. The threshold, looking out. */
  annex_roof_door: p(91.62, 34.61, -411.25, EAST),
} as const satisfies Record<string, Place>;
export type PlaceName = keyof typeof PLACES;

export type Places = Readonly<Record<PlaceName, Place>>;

/** A point given from a place: metres to its right, up, and forward. */
export function from(place: Place, right: number, up: number, forward: number): V3 {
  const { pos, yaw } = place;
  return { x: pos.x + Math.cos(yaw) * right - Math.sin(yaw) * forward, y: pos.y + up, z: pos.z - Math.sin(yaw) * right - Math.cos(yaw) * forward };
}
