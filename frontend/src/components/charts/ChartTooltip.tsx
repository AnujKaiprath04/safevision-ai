import type { ReactNode } from "react";

/**
 * One floating readout for a chart. Positioned inside the chart's relative wrapper and kept on-screen.
 * Values lead (strong), labels follow (muted). It only repeats what the table view also shows.
 */
export function ChartTooltip({ x, y, width, children }: { x: number; y: number; width: number; children: ReactNode }) {
  const left = Math.min(Math.max(x + 12, 0), Math.max(0, width - 220));
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute z-10 w-max max-w-[220px] rounded-xl border bg-popover px-3 py-2 backdrop-blur-xl text-xs text-popover-foreground shadow-md"
      style={{ left, top: Math.max(0, y - 8) }}
    >
      {children}
    </div>
  );
}

export function TooltipRow({ value, label, swatch }: { value: ReactNode; label: ReactNode; swatch?: string }) {
  return (
    <div className="flex items-center gap-2">
      {swatch && <span className="h-0.5 w-3 shrink-0 rounded-full" style={{ background: swatch }} />}
      <span className="font-semibold tabular-nums">{value}</span>
      <span className="text-muted-foreground">{label}</span>
    </div>
  );
}
