// Isometric projection for the Equilibrium scene: plate units (x, y on the ground, z up) to SVG pixels.
// x runs down-right, y runs down-left; the viewer looks from +x, +y, so the faces at x+w and y+d show.

export interface Iso {
  k: number; // pixels per unit
  ox: number; // screen position of (0, 0, 0)
  oy: number;
}

export const COS = Math.cos(Math.PI / 6);
export const SIN = 0.5;

export function at(iso: Iso, x: number, y: number, z = 0): [number, number] {
  return [iso.ox + (x - y) * COS * iso.k, iso.oy + (x + y) * SIN * iso.k - z * iso.k];
}

export function pts(iso: Iso, points: [number, number, number][]): string {
  return points.map(([x, y, z]) => at(iso, x, y, z).map((v) => v.toFixed(1)).join(",")).join(" ");
}

/** The three visible faces of a box: top, the left face (y + d) and the right face (x + w). */
export function box(iso: Iso, x: number, y: number, z: number, w: number, d: number, h: number) {
  const t = z + h;
  return {
    top: pts(iso, [
      [x, y, t],
      [x + w, y, t],
      [x + w, y + d, t],
      [x, y + d, t],
    ]),
    left: pts(iso, [
      [x, y + d, z],
      [x + w, y + d, z],
      [x + w, y + d, t],
      [x, y + d, t],
    ]),
    right: pts(iso, [
      [x + w, y, z],
      [x + w, y + d, z],
      [x + w, y + d, t],
      [x + w, y, t],
    ]),
  };
}

/** A circle of radius r on the ground plane drawn as its iso ellipse. */
export function ring(iso: Iso, r: number) {
  return { rx: r * Math.SQRT2 * COS * iso.k, ry: r * Math.SQRT2 * SIN * iso.k };
}

/** The SVG transform that maps a flat (u, v) drawing onto the ground plane at a point: for fans and lids. */
export function groundMatrix(iso: Iso, x: number, y: number, z: number): string {
  const [cx, cy] = at(iso, x, y, z);
  return `translate(${cx.toFixed(1)} ${cy.toFixed(1)}) matrix(${COS.toFixed(4)} ${SIN} ${(-COS).toFixed(4)} ${SIN} 0 0)`;
}

/** A deterministic random sequence, so the garden grows the same way on every visit. */
export function seeded(seed: number) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const smoothstep = (a: number, b: number, v: number) => {
  const t = clamp((v - a) / (b - a));
  return t * t * (3 - 2 * t);
};
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
