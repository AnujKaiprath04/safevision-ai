import { CheckCircle2, CircleDot, Eye, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { STATUS_LABELS, type IncidentStatus } from "@/lib/types";

// Status uses neutral styles; colour is reserved for severity.
const ICONS = { open: CircleDot, acknowledged: Eye, resolved: CheckCircle2, false_positive: XCircle };

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  const Icon = ICONS[status];
  return (
    <Badge variant={status === "open" ? "outline" : "muted"}>
      <Icon aria-hidden="true" />
      {STATUS_LABELS[status]}
    </Badge>
  );
}
