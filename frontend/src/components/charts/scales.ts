import type { Severity } from "@/lib/types";

// Most severe at the bottom, on the baseline, where it is easiest to compare.
export const STACK_ORDER: Severity[] = ["critical", "high", "medium", "low"];
export const SEV_FILL: Record<Severity, string> = {
  critical: "var(--sev-critical)",
  high: "var(--sev-high)",
  medium: "var(--sev-medium)",
  low: "var(--sev-low)",
};

export const HEAT_STEPS = 7;

/** One hue, light to dark (dark mode: dark to bright). Zero stays the empty surface so "none" reads as none. */
export function heatColor(v: number, max: number): string {
  if (v <= 0 || max <= 0) return "var(--muted)";
  const step = Math.min(HEAT_STEPS, Math.max(1, Math.ceil((v / max) * HEAT_STEPS)));
  return `var(--seq-${step})`;
}

export const hourLabel = (h: number) => `${String(h).padStart(2, "0")}:00`;
