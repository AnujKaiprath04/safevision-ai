import { useEffect, useRef, useState } from "react";

/** Width of an element, kept up to date with a ResizeObserver (charts redraw to fit). */
export function useElementWidth<T extends HTMLElement>(fallback = 640) {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (el.clientWidth) setWidth(el.clientWidth);
    const ro = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width) setWidth(Math.floor(entry.contentRect.width));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Round tick step (1, 2, 5 x 10^n) so that at most `maxTicks` intervals cover `v`. */
export function niceStep(v: number, maxTicks = 5, minStep = 1): number {
  const raw = Math.max(v, minStep) / maxTicks;
  const exp = 10 ** Math.floor(Math.log10(raw));
  for (const m of [1, 2, 5, 10]) if (m * exp >= raw) return Math.max(m * exp, minStep);
  return 10 * exp;
}

/** Axis maximum and ticks: whole multiples of a round step, at or above `v` (at least `min`). */
export function niceAxis(v: number, min = 4, maxTicks = 5): { max: number; ticks: number[] } {
  const step = niceStep(Math.max(v, min), maxTicks);
  const max = Math.ceil(Math.max(v, min) / step) * step;
  return { max, ticks: Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step) };
}

/** Rectangle with only the top corners rounded (data end), anchored flat on the baseline. */
export function topRoundedRect(x: number, y: number, w: number, h: number, r = 4): string {
  const rr = Math.max(0, Math.min(r, w / 2, h));
  return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`;
}

/** Rectangle with only the right corners rounded (horizontal bars). */
export function rightRoundedRect(x: number, y: number, w: number, h: number, r = 4): string {
  const rr = Math.max(0, Math.min(r, h / 2, w));
  return `M${x},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h - rr} Q${x + w},${y + h} ${x + w - rr},${y + h} H${x} Z`;
}

export function formatBucket(iso: string, unit: "hour" | "day", style: "short" | "long" = "short"): string {
  const d = new Date(iso);
  if (unit === "hour") {
    return new Intl.DateTimeFormat(undefined, style === "short" ? { hour: "2-digit", minute: "2-digit" } : { weekday: "short", hour: "2-digit", minute: "2-digit" }).format(d);
  }
  return new Intl.DateTimeFormat(undefined, style === "short" ? { day: "numeric", month: "short" } : { weekday: "long", day: "numeric", month: "long" }).format(d);
}
