import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import type { ReactNode } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDuration, formatInt, formatPct } from "@/lib/format";
import { complianceDelta, incidentsDelta } from "@/lib/kpi";
import type { Kpis } from "@/lib/types";

/**
 * Change vs the previous period, in words plus an arrow. No red/green: those colours are reserved
 * for severity, so "better" / "worse" carries the meaning.
 */
export function Delta({ text, better }: { text: string; better: boolean | null }) {
  const Icon = better === null ? Minus : text.startsWith("+") || text.includes("up") ? ArrowUpRight : ArrowDownRight;
  return (
    <p className="flex items-center gap-1 text-xs text-muted-foreground">
      <Icon className="size-3.5 shrink-0" aria-hidden="true" />
      <span>
        {text}
        {better !== null && <span className="font-medium text-foreground">{better ? " · better" : " · worse"}</span>}
      </span>
    </p>
  );
}

function Tile({ label, value, sub, delta }: { label: string; value: ReactNode; sub?: ReactNode; delta?: ReactNode }) {
  return (
    <Card>
      <CardContent className="space-y-1 pt-5 pb-5">
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className="text-2xl font-semibold tracking-tight">{value}</p>
        {sub && <p className="text-xs text-muted-foreground">{sub}</p>}
        {delta}
      </CardContent>
    </Card>
  );
}

export function KpiTiles({ k, prevLabel, loading }: { k?: Kpis; prevLabel: string; loading?: boolean }) {
  if (loading || !k) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
      </div>
    );
  }
  const cd = complianceDelta(k, prevLabel);
  const id = incidentsDelta(k, prevLabel);
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Tile
        label="PPE compliance"
        value={formatPct(k.compliance)}
        sub={k.person_frames ? `of ${formatInt(k.person_frames)} person-frames in PPE zones` : "No one was seen in a PPE zone"}
        delta={cd && <Delta {...cd} />}
      />
      <Tile
        label="Incidents"
        value={formatInt(k.incidents)}
        sub={`${formatInt(k.severe)} high or critical`}
        delta={id && <Delta {...id} />}
      />
      <Tile label="Open now" value={formatInt(k.open_now)} sub={`${formatInt(k.incidents_today)} detected today`} />
      <Tile
        label="Mean time to acknowledge"
        value={formatDuration(k.mtta_s)}
        sub={k.mtta_n ? `over ${formatInt(k.mtta_n)} acknowledged incidents` : "Nothing acknowledged yet"}
      />
      <Tile
        label="Mean time to resolve"
        value={formatDuration(k.mttr_s)}
        sub={k.mttr_n ? `over ${formatInt(k.mttr_n)} resolved incidents` : "Nothing resolved yet"}
      />
      <Tile
        label="False-positive rate"
        value={formatPct(k.false_positive_rate)}
        sub={k.reviewed ? `of ${formatInt(k.reviewed)} reviewed incidents` : "Nothing reviewed yet"}
      />
    </div>
  );
}
