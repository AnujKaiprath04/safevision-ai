import { useState } from "react";

import { ChartTooltip, TooltipRow } from "@/components/charts/ChartTooltip";
import { niceAxis, topRoundedRect, useElementWidth } from "@/components/charts/chart-utils";
import { formatClock, violationLabel } from "@/lib/format";
import { SEVERITY_LABELS, type VideoFinding, type VideoTimeline } from "@/lib/types";

const BAR_H = 110;
const TRACK_H = 22;
const GAP = 14;
const AXIS_H = 20;
const LEFT = 32;

interface Props {
  timeline: VideoTimeline;
  findings: VideoFinding[];
  duration: number;
  current: number;
  onSeek: (t: number) => void;
}

/**
 * Two rows on one time axis: violation boxes seen per time bucket (bars, one hue), and each finding as a
 * span from first sighting to last (severity colour, with its label in the tooltip and the list below).
 * Click anywhere to move the video there.
 */
export function VideoTimelineChart({ timeline, findings, duration, current, onSeek }: Props) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const pts = timeline.points;
  const plotW = Math.max(100, width - LEFT - 8);
  const total = Math.max(duration, pts.length * timeline.step_s, 1);
  const x = (t: number) => LEFT + (t / total) * plotW;
  const counts = pts.map((p) => Object.values(p.violations).reduce((a, b) => a + b, 0));
  const axis = niceAxis(Math.max(...counts, 0), 4, 3);
  const y = (v: number) => BAR_H - (v / axis.max) * BAR_H;
  const band = (timeline.step_s / total) * plotW;
  const barW = Math.max(1, band - (band > 4 ? 2 : 0));
  const trackY = BAR_H + GAP;
  const height = trackY + TRACK_H + AXIS_H;
  const tickStep = niceAxis(total, 10, 6).ticks[1] || total;
  const timeTicks = Array.from({ length: Math.floor(total / tickStep) + 1 }, (_, i) => i * tickStep);

  const seekFrom = (clientX: number, el: SVGSVGElement) => {
    const r = el.getBoundingClientRect();
    const t = ((clientX - r.left - LEFT) / plotW) * total;
    return Math.min(Math.max(t, 0), total);
  };
  const hovered = hover === null ? null : pts[Math.min(pts.length - 1, Math.floor(hover / timeline.step_s))];

  return (
    <div ref={ref} className="relative">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Timeline of ${formatClock(total)}: ${findings.length} findings. Use the findings list to jump with the keyboard.`}
        className="cursor-pointer select-none"
        onMouseMove={(e) => setHover(seekFrom(e.clientX, e.currentTarget))}
        onMouseLeave={() => setHover(null)}
        onClick={(e) => onSeek(seekFrom(e.clientX, e.currentTarget))}
      >
        {axis.ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={LEFT + plotW} y1={y(t)} y2={y(t)} stroke="var(--chart-grid)" />
            <text x={LEFT - 6} y={y(t)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px]">
              {t}
            </text>
          </g>
        ))}
        {pts.map((p, i) =>
          counts[i] > 0 ? (
            <path key={p.t} d={topRoundedRect(x(p.t), y(counts[i]), barW, BAR_H - y(counts[i]), Math.min(2, barW / 2))} fill="var(--seq-5)" />
          ) : null,
        )}
        <line x1={LEFT} x2={LEFT + plotW} y1={BAR_H} y2={BAR_H} stroke="var(--chart-axis)" />
        <rect x={LEFT} y={trackY} width={plotW} height={TRACK_H} rx={4} fill="var(--muted)" />
        {findings.map((f) => (
          <rect
            key={f.id}
            x={x(f.t_start)}
            y={trackY + 3}
            width={Math.max(4, x(f.t_end) - x(f.t_start))}
            height={TRACK_H - 6}
            rx={3}
            fill={`var(--sev-${f.severity})`}
            stroke="var(--card)"
            strokeWidth={1}
          />
        ))}
        {timeTicks.map((t, i) => (
          <text
            key={t}
            x={x(t)}
            y={trackY + TRACK_H + 14}
            textAnchor={i === 0 ? "start" : x(t) > LEFT + plotW - 20 ? "end" : "middle"}
            className="fill-muted-foreground text-[10px]"
          >
            {formatClock(t)}
          </text>
        ))}
        <line x1={x(current)} x2={x(current)} y1={0} y2={trackY + TRACK_H} stroke="var(--foreground)" strokeWidth={1.5} />
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={0} y2={trackY + TRACK_H} stroke="var(--chart-axis)" strokeDasharray="3 3" />}
      </svg>
      {hover !== null && hovered && (
        <ChartTooltip x={x(hover)} y={8} width={width}>
          <div className="mb-1 font-medium">{formatClock(hover)}</div>
          <TooltipRow value={hovered.people} label="people (most in one frame)" />
          {Object.entries(hovered.violations).map(([k, v]) => (
            <TooltipRow key={k} value={v} label={`${violationLabel(k)} boxes`} />
          ))}
          {findings
            .filter((f) => hover >= f.t_start - 0.5 && hover <= f.t_end + 0.5)
            .map((f) => (
              <TooltipRow key={f.id} value={SEVERITY_LABELS[f.severity]} label={f.title} />
            ))}
        </ChartTooltip>
      )}
    </div>
  );
}
