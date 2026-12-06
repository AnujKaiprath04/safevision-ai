// Mirrors backend/app/ml/geometry.py so the zone editor can warn before saving.
import type { Point } from "./types";

function orientation(a: Point, b: Point, c: Point): number {
  const v = (b[1] - a[1]) * (c[0] - b[0]) - (b[0] - a[0]) * (c[1] - b[1]);
  if (Math.abs(v) < 1e-12) return 0;
  return v > 0 ? 1 : 2;
}

function onSegment(a: Point, b: Point, c: Point): boolean {
  return (
    Math.min(a[0], c[0]) <= b[0] && b[0] <= Math.max(a[0], c[0]) && Math.min(a[1], c[1]) <= b[1] && b[1] <= Math.max(a[1], c[1])
  );
}

export function segmentsIntersect(p1: Point, q1: Point, p2: Point, q2: Point): boolean {
  const o1 = orientation(p1, q1, p2);
  const o2 = orientation(p1, q1, q2);
  const o3 = orientation(p2, q2, p1);
  const o4 = orientation(p2, q2, q1);
  if (o1 !== o2 && o3 !== o4) return true;
  return (
    (o1 === 0 && onSegment(p1, p2, q1)) ||
    (o2 === 0 && onSegment(p1, q2, q1)) ||
    (o3 === 0 && onSegment(p2, p1, q2)) ||
    (o4 === 0 && onSegment(p2, q1, q2))
  );
}

export function isSimplePolygon(pts: Point[]): boolean {
  const n = pts.length;
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      if (j === i + 1 || (i === 0 && j === n - 1)) continue;
      if (segmentsIntersect(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n])) return false;
    }
  }
  return true;
}

export function polygonArea(pts: Point[]): number {
  let s = 0;
  for (let i = 0; i < pts.length; i++) {
    const [x1, y1] = pts[i];
    const [x2, y2] = pts[(i + 1) % pts.length];
    s += x1 * y2 - x2 * y1;
  }
  return Math.abs(s) / 2;
}

/** Returns a plain-language problem with the outline, or undefined if it can be saved. */
export function polygonProblem(pts: Point[]): string | undefined {
  if (pts.length < 3) return "Click at least 3 points on the picture.";
  if (!isSimplePolygon(pts)) return "The outline crosses itself. Undo a point and try again.";
  if (polygonArea(pts) < 0.0005) return "The zone is too small.";
  return undefined;
}

/** Convert a click on an element to normalised 0..1 coordinates, clamped to the frame. */
export function toNormalised(clientX: number, clientY: number, rect: DOMRect): Point {
  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  return [Number(clamp((clientX - rect.left) / rect.width).toFixed(4)), Number(clamp((clientY - rect.top) / rect.height).toFixed(4))];
}
