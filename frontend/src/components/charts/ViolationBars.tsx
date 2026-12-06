import { useState } from "react";

import { formatPct } from "@/lib/format";
import type { ViolationStats } from "@/lib/types";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";
import { rightRoundedRect, useElementWidth } from "./chart-utils";

const ROW = 34;
const BAR = 16;
const VALUE_W = 48;

/** Horizontal bars, one hue (identity is the label, not the colour), value labelled at the bar end. */
export function ViolationBars({ rows }: { rows: ViolationStats[] }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const labelW = Math.round(Math.min(190, width * 0.36));
  const maxChars = Math.floor((labelW - 12) / 6.6);
  const innerW = Math.max(width - labelW - VALUE_W, 40);
  const max = Math.max(1, ...rows.map((r) => r.incidents));
  const height = rows.length * ROW;
  const hr = hover !== null ? rows[hover] : undefined;

  return (
    <div ref={ref} className="relative w-full">
      <svg width={width} height={height} role="img" aria-label="Incidents by violation type">
        <line x1={labelW} x2={labelW} y2={height} stroke="var(--chart-axis)" />
        {rows.map((r, i) => {
          const w = Math.max(2, (r.incidents / max) * innerW);
          const y = i * ROW + (ROW - BAR) / 2;
          return (
            <g key={r.violation} opacity={hover === null || hover === i ? 1 : 0.55}>
              <text x={labelW - 10} y={y + BAR / 2} dy="0.32em" textAnchor="end" className="fill-foreground text-[12px]">
                {r.label.length > maxChars ? `${r.label.slice(0, maxChars - 1)}…` : r.label}
              </text>
              <path d={rightRoundedRect(labelW, y, w, BAR)} fill="var(--primary)" />
              <text x={labelW + w + 6} y={y + BAR / 2} dy="0.32em" className="fill-foreground text-[12px] font-medium tabular-nums">
                {r.incidents}
              </text>
              <rect
                x={0}
                y={i * ROW}
                width={width}
                height={ROW}
                fill="transparent"
                tabIndex={0}
                role="img"
                aria-label={`${r.label}: ${r.incidents} incidents, average risk ${r.avg_risk}, false positives ${formatPct(r.false_positive_rate, 0)} of reviewed`}
                onPointerEnter={() => setHover(i)}
                onPointerLeave={() => setHover(null)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                className="outline-none focus-visible:stroke-ring focus-visible:stroke-2"
              />
            </g>
          );
        })}
      </svg>
      {hr && (
        <ChartTooltip x={labelW + (hr.incidents / max) * innerW} y={hover! * ROW} width={width}>
          <p className="mb-1 font-medium">{hr.label}</p>
          <TooltipRow value={hr.incidents} label="incidents" swatch="var(--primary)" />
          <TooltipRow value={hr.avg_risk} label="average risk" />
          <TooltipRow value={formatPct(hr.false_positive_rate, 0)} label="false positives (of reviewed)" />
        </ChartTooltip>
      )}
    </div>
  );
}
