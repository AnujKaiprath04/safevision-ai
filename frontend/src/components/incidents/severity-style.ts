import { AlertOctagon, AlertTriangle, CircleAlert, Info, type LucideIcon } from "lucide-react";

import type { Severity } from "@/lib/types";

// Severity is the only place red/amber/green appear. The colour sits on the icon and a
// tinted background; the text stays in the normal ink so it passes WCAG AA in both themes.
export const SEVERITY_STYLE: Record<Severity, { icon: LucideIcon; tone: string }> = {
  critical: { icon: AlertOctagon, tone: "bg-sev-critical/12 border-sev-critical/40 [&_svg]:text-sev-critical" },
  high: { icon: AlertTriangle, tone: "bg-sev-high/12 border-sev-high/40 [&_svg]:text-sev-high" },
  medium: { icon: CircleAlert, tone: "bg-sev-medium/15 border-sev-medium/50 [&_svg]:text-sev-medium" },
  low: { icon: Info, tone: "bg-sev-low/12 border-sev-low/40 [&_svg]:text-sev-low" },
};
