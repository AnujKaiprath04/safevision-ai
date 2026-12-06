import { useState } from "react";

import type { HeatmapRow } from "@/lib/types";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";
import { useElementWidth } from "./chart-utils";
import { heatColor, HEAT_STEPS, hourLabel } from "./scales";

const LABEL_W = 150;
const CELL_H = 38;
const GAP = 2;
const TOP = 20;


export function HeatmapLegend({ max }: { max: number }) {
  return (
    <div className="flex items-center gap-2 text-xs text-muted-foreground" aria-hidden="true">
      <span>0</span>
      <span className="size-3 rounded-[3px] border" style={{ background: "var(--muted)" }} />
      {Array.from({ length: HEAT_STEPS }, (_, i) => (
        <span key={i} className="h-3 w-5 rounded-[3px]" style={{ background: `var(--seq-${i + 1})` }} />
      ))}
      <span className="tabular-nums">{max} incidents</span>
    </div>
  );
}

export function ZoneHourHeatmap({ rows, max }: { rows: HeatmapRow[]; max: number }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<{ r: number; h: number } | null>(null);
  const labelW = width < 520 ? 100 : LABEL_W;
  const cellW = Math.max(8, (width - labelW) / 24);
  const height = TOP + rows.length * CELL_H;
  const hr = hover ? rows[hover.r] : undefined;

  return (
    <div ref={ref} className="relative w-full">
      <svg width={width} height={height} role="img" aria-label="Incidents per zone and hour of day">
        {Array.from({ length: 24 }, (_, h) =>
          h % (cellW < 18 ? 6 : 3) === 0 ? (
            <text key={h} x={labelW + h * cellW} y={12} className="fill-muted-foreground text-[11px] tabular-nums">
              {hourLabel(h)}
            </text>
          ) : null,
        )}
        {rows.map((row, r) => (
          <g key={row.zone_id ?? "none"} transform={`translate(0,${TOP + r * CELL_H})`}>
            <text x={0} y={CELL_H / 2 - 5} dy="0.2em" className="fill-foreground text-[12px] font-medium">
              {truncate(row.zone_name, labelW < 120 ? 13 : 20)}
            </text>
            <text x={0} y={CELL_H / 2 + 9} dy="0.2em" className="fill-muted-foreground text-[10px]">
              {truncate(row.camera_name ?? "", labelW < 120 ? 15 : 24)}
            </text>
            {row.hours.map((v, h) => (
              <rect
                key={h}
                x={labelW + h * cellW + GAP / 2}
                y={GAP / 2}
                width={cellW - GAP}
                height={CELL_H - GAP}
                rx={3}
                fill={heatColor(v, max)}
                stroke={hover?.r === r && hover.h === h ? "var(--foreground)" : "none"}
                strokeWidth={1.5}
                tabIndex={v > 0 ? 0 : -1}
                role="img"
                aria-label={`${row.zone_name}, ${hourLabel(h)} to ${hourLabel((h + 1) % 24)}: ${v} incidents`}
                onPointerEnter={() => setHover({ r, h })}
                onPointerLeave={() => setHover(null)}
                onFocus={() => setHover({ r, h })}
                onBlur={() => setHover(null)}
                className="outline-none"
              />
            ))}
          </g>
        ))}
      </svg>
      {hover && hr && (
        <ChartTooltip x={labelW + (hover.h + 1) * cellW} y={TOP + hover.r * CELL_H} width={width}>
          <p className="mb-1 font-medium">
            {hr.zone_name} · {hourLabel(hover.h)} to {hourLabel((hover.h + 1) % 24)}
          </p>
          <TooltipRow value={hr.hours[hover.h]} label="incidents" />
          <TooltipRow value={hr.total} label="in this zone, all hours" />
        </ChartTooltip>
      )}
    </div>
  );
}

function truncate(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}
