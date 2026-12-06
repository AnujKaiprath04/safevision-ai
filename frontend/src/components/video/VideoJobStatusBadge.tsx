import { AlertTriangle, Ban, CheckCircle2, Clock, Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { VideoJob } from "@/lib/types";

/** Neutral badge with an icon and words (red/amber/green stay reserved for severity). */
export function VideoJobStatusBadge({ job }: { job: VideoJob }) {
  switch (job.status) {
    case "queued":
      return (
        <Badge variant="outline">
          <Clock aria-hidden="true" /> Waiting
        </Badge>
      );
    case "running":
      return (
        <span className="inline-flex min-w-28 flex-col gap-1">
          <Badge variant="outline">
            <Loader2 className="animate-spin" aria-hidden="true" /> {job.cancel_requested ? "Stopping" : `Analysing ${job.progress}%`}
          </Badge>
          <span className="h-1 w-full overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100} aria-label="Progress">
            <span className="block h-full bg-primary transition-[width]" style={{ width: `${job.progress}%` }} />
          </span>
        </span>
      );
    case "done":
      return (
        <Badge variant="muted">
          <CheckCircle2 aria-hidden="true" /> Done
        </Badge>
      );
    case "failed":
      return (
        <Badge variant="outline" title={job.error ?? undefined}>
          <AlertTriangle aria-hidden="true" /> Failed
        </Badge>
      );
    default:
      return (
        <Badge variant="outline">
          <Ban aria-hidden="true" /> Stopped
        </Badge>
      );
  }
}
