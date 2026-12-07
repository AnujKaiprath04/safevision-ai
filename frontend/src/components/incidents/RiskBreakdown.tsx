import type { RiskFactor } from "@/lib/types";

/**
 * One bar per factor. The grey track is the most the factor can add (its weight), the fill is
 * what it added. A single series, so one colour (the accent), with the value written beside it.
 */
export function RiskBreakdown({ factors, score }: { factors: RiskFactor[]; score: number }) {
  const max = Math.max(...factors.map((f) => f.weight * 100));
  return (
    <div className="space-y-3">
      <ul className="space-y-3" aria-label="Risk score breakdown">
        {factors.map((f) => (
          <li key={f.name} className="space-y-1">
            <div className="flex items-baseline justify-between gap-2 text-sm">
              <span className="font-medium">{f.label}</span>
              <span className="tabular-nums text-muted-foreground">
                <span className="font-medium text-foreground">+{f.contribution.toFixed(1)}</span> of {Math.round(f.weight * 100)}
              </span>
            </div>
            {/* Grey track = the most this factor can add (its weight); fill = what it added. */}
            <div className="h-2 rounded-full bg-muted" style={{ width: `${((f.weight * 100) / max) * 100}%` }} aria-hidden="true">
              <div className="h-2 rounded-full bg-primary" style={{ width: `${Math.max(2, f.value * 100)}%` }} />
            </div>
            <p className="text-xs text-muted-foreground">{f.detail}</p>
          </li>
        ))}
      </ul>
      <p className="border-t pt-3 text-sm">
        Total <span className="font-semibold tabular-nums">{score}</span>
        <span className="text-muted-foreground"> / 100 = sum of weight × value for each factor</span>
      </p>
    </div>
  );
}
