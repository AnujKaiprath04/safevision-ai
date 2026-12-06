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

/** Video time: 42 -> "00:42", 3725 -> "1:02:05". */
export function formatClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function formatBytes(n: number): string {
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

/** "no_helmet" -> "no helmet". */
export const violationLabel = (v: string) => v.replace(/^no_/, "no ").replace(/_/g, " ");
