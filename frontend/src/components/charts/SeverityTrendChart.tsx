import { useState } from "react";

import { SEVERITY_STYLE } from "@/components/incidents/severity-style";
import { SEVERITY_LABELS, type TrendPoint } from "@/lib/types";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";
import { SEV_FILL, STACK_ORDER } from "./scales";
import { formatBucket, niceAxis, topRoundedRect, useElementWidth } from "./chart-utils";


const H = 240;
const M = { top: 8, right: 8, bottom: 28, left: 36 };
const GAP = 2; // surface-coloured gap between stacked segments

/** Severity is a status, so the legend always pairs the colour with its icon and word. */
export function SeverityLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Legend">
      {STACK_ORDER.map((s) => {
        const Icon = SEVERITY_STYLE[s].icon;
        return (
          <li key={s} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-[3px]" style={{ background: SEV_FILL[s] }} aria-hidden="true" />
            <Icon className="size-3.5" style={{ color: SEV_FILL[s] }} aria-hidden="true" />
            {SEVERITY_LABELS[s]}
          </li>
        );
      })}
    </ul>
  );
}

export function SeverityTrendChart({ points, unit }: { points: TrendPoint[]; unit: "hour" | "day" }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const innerW = Math.max(width - M.left - M.right, 50);
  const innerH = H - M.top - M.bottom;
  const { max, ticks } = niceAxis(Math.max(0, ...points.map((p) => p.total)));
  const y = (v: number) => (v / max) * innerH;
  const band = innerW / Math.max(points.length, 1);
  const barW = Math.max(3, Math.min(band * 0.68, 36));
  const labelEvery = Math.ceil(points.length / Math.max(1, Math.floor(innerW / 56)));

  return (
    <div ref={ref} className="relative w-full">
      <svg width={width} height={H} role="img" aria-label={`Incidents per ${unit} by severity`}>
        <g transform={`translate(${M.left},${M.top})`}>
          {ticks.map((t) => (
            <g key={t} transform={`translate(0,${innerH - y(t)})`}>
              <line x2={innerW} stroke={t === 0 ? "var(--chart-axis)" : "var(--chart-grid)"} strokeWidth={1} />
              <text x={-8} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px] tabular-nums">
                {t}
              </text>
            </g>
          ))}
          {points.map((p, i) => {
            const x = i * band + (band - barW) / 2;
            let base = innerH;
            const top = STACK_ORDER.filter((s) => p[s] > 0).at(-1);
            return (
              <g key={p.start} opacity={hover === null || hover === i ? 1 : 0.55}>
                {STACK_ORDER.map((s) => {
                  if (!p[s]) return null;
                  const h = y(p[s]);
                  base -= h;
                  const segH = Math.max(h - (s === top ? 0 : GAP), 1);
                  return s === top ? (
                    <path key={s} d={topRoundedRect(x, base, barW, segH)} fill={SEV_FILL[s]} />
                  ) : (
                    <rect key={s} x={x} y={base + GAP} width={barW} height={segH} fill={SEV_FILL[s]} />
                  );
                })}
                {i % labelEvery === 0 && (
                  <text x={x + barW / 2} y={innerH + 18} textAnchor="middle" className="fill-muted-foreground text-[11px]">
                    {formatBucket(p.start, unit)}
                  </text>
                )}
                {/* Hit target: the whole column, bigger than the bar. */}
                <rect
                  x={i * band}
                  y={0}
                  width={band}
                  height={innerH}
                  fill="transparent"
                  tabIndex={0}
                  role="img"
                  aria-label={`${formatBucket(p.start, unit, "long")}: ${p.total} incidents, ${STACK_ORDER.map((s) => `${p[s]} ${SEVERITY_LABELS[s].toLowerCase()}`).join(", ")}`}
                  onPointerEnter={() => setHover(i)}
                  onPointerLeave={() => setHover(null)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  className="outline-none focus-visible:stroke-ring focus-visible:stroke-2"
                />
              </g>
            );
          })}
        </g>
      </svg>
      {hover !== null && points[hover] && (
        <ChartTooltip x={M.left + hover * band + band} y={M.top + innerH - y(points[hover].total)} width={width}>
          <p className="mb-1 font-medium">{formatBucket(points[hover].start, unit, "long")}</p>
          <TooltipRow value={points[hover].total} label="incidents" />
          {STACK_ORDER.map((s) => (
            <TooltipRow key={s} value={points[hover][s]} label={SEVERITY_LABELS[s]} swatch={SEV_FILL[s]} />
          ))}
        </ChartTooltip>
      )}
    </div>
  );
}
