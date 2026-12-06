import { type KeyboardEvent, type PointerEvent, useState } from "react";

import { formatInt, formatPct } from "@/lib/format";
import type { TrendPoint } from "@/lib/types";

import { ChartTooltip, TooltipRow } from "./ChartTooltip";
import { formatBucket, useElementWidth } from "./chart-utils";

const H = 220;
const M = { top: 12, right: 12, bottom: 28, left: 44 };

/** Compliance % over time: one series, so no legend box; the card title names it. Gaps where no one was seen. */
export function ComplianceTrendChart({ points, unit }: { points: TrendPoint[]; unit: "hour" | "day" }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const innerW = Math.max(width - M.left - M.right, 50);
  const innerH = H - M.top - M.bottom;
  const values = points.map((p) => p.compliance).filter((v): v is number => v !== null);
  // A line chart may start above zero: snap the floor to a round step below the lowest value.
  const minV = values.length ? Math.min(...values) : 0.8;
  const tickStep = 1 - minV > 0.4 ? 0.2 : 1 - minV > 0.15 ? 0.1 : 0.05;
  const lo = Math.max(0, Math.floor((minV - 0.01) / tickStep) * tickStep);
  const hi = 1;
  const step = points.length > 1 ? innerW / (points.length - 1) : 0;
  const x = (i: number) => (points.length > 1 ? i * step : innerW / 2);
  const y = (v: number) => innerH - ((v - lo) / (hi - lo)) * innerH;
  const tickVals = Array.from({ length: Math.round((hi - lo) / tickStep) + 1 }, (_, i) => lo + i * tickStep);
  const labelEvery = Math.ceil(points.length / Math.max(1, Math.floor(innerW / 56)));

  // Path with breaks over buckets that have no data.
  let d = "";
  let pen = false;
  points.forEach((p, i) => {
    if (p.compliance === null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${x(i)},${y(p.compliance)} `;
    pen = true;
  });

  const nearest = (clientX: number, rect: DOMRect) => {
    const px = clientX - rect.left - M.left;
    return Math.min(points.length - 1, Math.max(0, Math.round(step ? px / step : 0)));
  };
  const onMove = (e: PointerEvent<SVGRectElement>) => setHover(nearest(e.clientX, e.currentTarget.ownerSVGElement!.getBoundingClientRect()));
  const onKey = (e: KeyboardEvent<SVGRectElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setHover((h) => Math.min(points.length - 1, Math.max(0, (h ?? -1) + (e.key === "ArrowRight" ? 1 : -1))));
  };
  const hp = hover !== null ? points[hover] : undefined;

  return (
    <div ref={ref} className="relative w-full">
      <svg width={width} height={H} role="img" aria-label={`Compliance per ${unit}`}>
        <g transform={`translate(${M.left},${M.top})`}>
          {tickVals.map((t, i) => (
            <g key={t} transform={`translate(0,${y(t)})`}>
              <line x2={innerW} stroke={i === 0 ? "var(--chart-axis)" : "var(--chart-grid)"} strokeWidth={1} />
              <text x={-8} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px] tabular-nums">
                {Math.round(t * 100)}%
              </text>
            </g>
          ))}
          {points.map(
            (p, i) =>
              i % labelEvery === 0 && (
                <text
                  key={p.start}
                  x={x(i)}
                  y={innerH + 18}
                  textAnchor={x(i) < 30 ? "start" : x(i) > innerW - 30 ? "end" : "middle"} className="fill-muted-foreground text-[11px]">
                  {formatBucket(p.start, unit)}
                </text>
              ),
          )}
          {hp && <line x1={x(hover!)} x2={x(hover!)} y2={innerH} stroke="var(--chart-axis)" strokeWidth={1} />}
          <path d={d} fill="none" stroke="var(--primary)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {points.map((p, i) =>
            p.compliance === null ? null : (
              <circle
                key={p.start}
                cx={x(i)}
                cy={y(p.compliance)}
                r={hover === i ? 5 : points.length <= 31 ? 4 : 0}
                fill="var(--primary)"
                stroke="var(--card)"
                strokeWidth={2}
              />
            ),
          )}
          <rect
            width={innerW}
            height={innerH}
            fill="transparent"
            tabIndex={0}
            aria-label="Compliance over time. Use the left and right arrow keys to read each point."
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
            onKeyDown={onKey}
            onBlur={() => setHover(null)}
            className="outline-none focus-visible:stroke-ring focus-visible:stroke-2"
          />
        </g>
      </svg>
      {hp && (
        <>
          <ChartTooltip x={M.left + x(hover!)} y={M.top + (hp.compliance !== null ? y(hp.compliance) : innerH / 2)} width={width}>
            <p className="mb-1 font-medium">{formatBucket(hp.start, unit, "long")}</p>
            <TooltipRow value={formatPct(hp.compliance)} label="compliant" swatch="var(--primary)" />
            <TooltipRow value={formatInt(hp.person_frames)} label="person-frames checked" />
          </ChartTooltip>
          <p className="sr-only" aria-live="polite">
            {`${formatBucket(hp.start, unit, "long")}: ${formatPct(hp.compliance)} compliant`}
          </p>
        </>
      )}
    </div>
  );
}
