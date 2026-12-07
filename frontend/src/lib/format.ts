/** Human-friendly date/time in the viewer's locale and time zone. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("");
}

/** 0.8613 -> "86.1%". */
export function formatPct(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? "No data" : `${(v * 100).toFixed(digits)}%`;
}

/** Seconds -> "45 s", "3.5 min", "2.1 h". */
export function formatDuration(s: number | null | undefined): string {
  if (s === null || s === undefined) return "No data";
  if (s < 60) return `${Math.round(s)} s`;
  if (s < 3600) return `${(s / 60).toFixed(1)} min`;
  return `${(s / 3600).toFixed(1)} h`;
}

export function formatInt(n: number): string {
  return new Intl.NumberFormat().format(n);
}
