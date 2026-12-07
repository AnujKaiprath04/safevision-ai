import { SEVERITY_STYLE } from "@/components/incidents/severity-style";
import { cn } from "@/lib/utils";
import { SEVERITY_LABELS, type Severity } from "@/lib/types";


export function SeverityBadge({ severity, score, className }: { severity: Severity; score?: number; className?: string }) {
  const { icon: Icon, tone } = SEVERITY_STYLE[severity];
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
