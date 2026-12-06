import { AlertOctagon, AlertTriangle, CircleAlert, Info, type LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";
import { SEVERITY_LABELS, type Severity } from "@/lib/types";

// Severity is the only place red/amber/green appear. The colour sits on the icon and a
// tinted background; the text stays in the normal ink so it passes WCAG AA in both themes.
const STYLE: Record<Severity, { icon: LucideIcon; tone: string }> = {
  critical: { icon: AlertOctagon, tone: "bg-sev-critical/12 border-sev-critical/40 [&_svg]:text-sev-critical" },
  high: { icon: AlertTriangle, tone: "bg-sev-high/12 border-sev-high/40 [&_svg]:text-sev-high" },
  medium: { icon: CircleAlert, tone: "bg-sev-medium/15 border-sev-medium/50 [&_svg]:text-sev-medium" },
  low: { icon: Info, tone: "bg-sev-low/12 border-sev-low/40 [&_svg]:text-sev-low" },
};

export function SeverityBadge({ severity, score, className }: { severity: Severity; score?: number; className?: string }) {
  const { icon: Icon, tone } = STYLE[severity];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap text-foreground [&_svg]:size-3.5",
        tone,
        className,
      )}
    >
      <Icon aria-hidden="true" />
      {SEVERITY_LABELS[severity]}
      {score !== undefined && <span className="text-muted-foreground tabular-nums">· {score}</span>}
    </span>
  );
}
