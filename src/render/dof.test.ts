import { expect, it } from 'vitest';
import { blurRadius } from './dof';

it('makes the blur disc a full-frame lens makes', () => {
  // 50 mm at f/2 focused at 3 m: a point at infinity becomes a disc of 50^2 / (2 x 2950) = 0.424 mm on a 36 mm negative.
  expect(blurRadius(18 / 50, 2, 3, 1920) * 2).toBeCloseTo((0.4237 / 36) * 1920, 1);
  // Stopping down two stops halves the disc.
  expect(blurRadius(18 / 50, 4, 3, 1920)).toBeCloseTo(blurRadius(18 / 50, 2, 3, 1920) / 2, 6);
});
