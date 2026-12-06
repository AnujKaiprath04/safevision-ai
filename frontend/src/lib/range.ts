/** Date-range presets for analytics. Ranges are computed in the viewer's own time zone. */

export const RANGE_PRESETS = [
  { value: "today", label: "Today" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
] as const;

export type RangePreset = (typeof RANGE_PRESETS)[number]["value"];

export function isRangePreset(v: string | null): v is RangePreset {
  return RANGE_PRESETS.some((p) => p.value === v);
}

export function viewerTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

/** `now` is injectable for tests. The end is rounded up to the next minute so query keys stay stable. */
export function rangeFor(preset: RangePreset, now: Date = new Date()): { from: string; to: string } {
  const to = new Date(Math.ceil(now.getTime() / 60_000) * 60_000);
  let from: Date;
  if (preset === "today") {
    from = new Date(now);
    from.setHours(0, 0, 0, 0);
  } else {
    const days = { "7d": 7, "30d": 30, "90d": 90 }[preset];
    from = new Date(to.getTime() - days * 86_400_000);
  }
  return { from: from.toISOString(), to: to.toISOString() };
}

export function previousLabel(preset: RangePreset): string {
  // The comparison period is always the same length, ending where this one starts.
  return preset === "today" ? "the same span before midnight" : `the previous ${preset.replace("d", "")} days`;
}

/** Today's date in the viewer's time zone, as YYYY-MM-DD. */
export function localToday(now: Date = new Date(), tz: string = viewerTimeZone()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}
