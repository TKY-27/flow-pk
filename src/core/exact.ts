/**
 * Transcendental functions that give the same bits in every engine. JavaScript leaves the last digits of Math.sin and its
 * relatives to the browser: Node 26 and Chrome 159 differ, and after 45 seconds two copies of one run were no longer the
 * same run. These use only + − × ÷ and square roots, which IEEE 754 fixes. Coefficients and method: fdlibm (Sun
 * Microsystems, freely distributable). The simulation must not call Math.sin, cos, tan, atan, atan2, asin, acos, exp or log;
 * tests/game/exact.test.ts looks for them.
 */
const HALF_PI = Math.PI / 2;
// pi/2 in three parts, so that taking whole quarters off an angle loses nothing.
const P1 = 1.57079632673412561417;
const P2 = 6.0771005063039659659e-11;
const P3 = 2.02226624871116645580e-21;

const kernelSin = (x: number): number => {
  const z = x * x;
  return x + x * z * (-1.66666666666666324348e-1 + z * (8.33333333332248946124e-3 + z * (-1.98412698298579493134e-4 + z * (2.75573137070700676789e-6 + z * (-2.50507602534068634195e-8 + z * 1.58969099521155010221e-10)))));
};
const kernelCos = (x: number): number => {
  const z = x * x;
  return 1 - (0.5 * z - z * z * (4.16666666666666019037e-2 + z * (-1.38888888888741095749e-3 + z * (2.48015872894767294178e-5 + z * (-2.75573143513906633035e-7 + z * (2.08757232129817482790e-9 + z * -1.13596475577881948265e-11))))));
};
/** sin(x + quarter * pi/2). Good to about 1e-15 for the angles a simulation has; loses digits beyond a million turns. */
const wave = (x: number, quarter: number): number => {
  const n = Math.round(x / HALF_PI);
  const r = x - n * P1 - n * P2 - n * P3;
  const q = (((n + quarter) % 4) + 4) % 4;
  return q === 0 ? kernelSin(r) : q === 1 ? kernelCos(r) : q === 2 ? -kernelSin(r) : -kernelCos(r);
};

export const sin = (x: number): number => wave(x, 0);
export const cos = (x: number): number => wave(x, 1);
export const tan = (x: number): number => wave(x, 0) / wave(x, 1);

const ATAN = [3.33333333333329318027e-1, -1.99999999998764832476e-1, 1.42857142725034663711e-1, -1.11111104054623557880e-1, 9.09088713343650656196e-2, -7.69187620504482999495e-2, 6.66107313738753120669e-2, -5.83357013379057348645e-2, 4.97687799461593236017e-2, -3.65315727442169155270e-2, 1.62858201153657823623e-2];
const ATAN_AT = [4.63647609000806093515e-1, 7.85398163397448278999e-1, 9.82793723247329054082e-1, HALF_PI];

export const atan = (x: number): number => {
  const a = Math.abs(x);
  let t = a;
  let at = -1;
  if (a >= 2.4375) {
    at = 3;
    t = -1 / a;
  } else if (a >= 1.1875) {
    at = 2;
    t = (a - 1.5) / (1 + 1.5 * a);
  } else if (a >= 0.6875) {
    at = 1;
    t = (a - 1) / (a + 1);
  } else if (a >= 0.4375) {
    at = 0;
    t = (2 * a - 1) / (2 + a);
  }
  const z = t * t;
  let s = 0;
  for (let i = ATAN.length - 1; i >= 0; i--) s = ATAN[i]! + z * s;
  const r = (at < 0 ? 0 : ATAN_AT[at]!) + (t - t * z * s);
  return x < 0 ? -r : r;
};

export const atan2 = (y: number, x: number): number => {
  if (x === 0 && y === 0) return x > 0 || Object.is(x, 0) ? y : Object.is(y, -0) ? -Math.PI : Math.PI;
  if (x === 0) return y > 0 ? HALF_PI : -HALF_PI;
  const a = atan(y / x);
  return x > 0 ? a : y < 0 || Object.is(y, -0) ? a - Math.PI : a + Math.PI;
};
export const asin = (x: number): number => (Math.abs(x) > 1 ? NaN : atan2(x, Math.sqrt((1 - x) * (1 + x))));
export const acos = (x: number): number => (Math.abs(x) > 1 ? NaN : atan2(Math.sqrt((1 - x) * (1 + x)), x));

const LN2_HI = 6.93147180369123816490e-1;
const LN2_LO = 1.90821492927058770002e-10;
const word = new DataView(new ArrayBuffer(8));
/** x * 2^n by exact multiplication, also into the subnormal numbers. */
const scale = (x: number, n: number): number => {
  const power = (k: number): number => {
    word.setUint32(0, (k + 1023) << 20);
    word.setUint32(4, 0);
    return word.getFloat64(0);
  };
  return n < -1022 ? x * power(-1022) * power(Math.max(-1022, n + 1022)) : n > 1023 ? x * power(1023) * power(Math.min(1023, n - 1023)) : x * power(n);
};

export const exp = (x: number): number => {
  if (Number.isNaN(x)) return NaN;
  if (x > 709.782712893384) return Infinity;
  if (x < -745.1332191019411) return 0;
  const k = Math.round(x / Math.LN2);
  const hi = x - k * LN2_HI;
  const lo = k * LN2_LO;
  const r = hi - lo;
  const t = r * r;
  const c = r - t * (1.66666666666666019037e-1 + t * (-2.77777777770155933842e-3 + t * (6.61375632143793436117e-5 + t * (-1.65339022054652515390e-6 + t * 4.13813679705723846039e-8))));
  return scale(1 - (lo - (r * c) / (2 - c) - hi), k);
};

export const log = (x: number): number => {
  if (x < 0 || Number.isNaN(x)) return NaN;
  if (x === 0) return -Infinity;
  if (x === Infinity) return Infinity;
  let k = 0;
  let v = x;
  if (v < 2.2250738585072014e-308) {
    v *= 18014398509481984; // 2^54
    k = -54;
  }
  word.setFloat64(0, v);
  const high = word.getUint32(0);
  k += (high >>> 20) - 1023;
  word.setUint32(0, (high & 0xfffff) | 0x3ff00000);
  let m = word.getFloat64(0);
  if (m > Math.SQRT2) {
    m /= 2;
    k++;
  }
  const f = m - 1;
  const s = f / (2 + f);
  const z = s * s;
  const r = z * (6.666666666666735130e-1 + z * (3.999999999940941908e-1 + z * (2.857142874366239149e-1 + z * (2.222219843214978396e-1 + z * (1.818357216161805012e-1 + z * (1.531383769920937332e-1 + z * 1.479819860511658591e-1))))));
  const h = 0.5 * f * f;
  return k * LN2_HI - (h - (s * (h + r) + k * LN2_LO) - f);
};
