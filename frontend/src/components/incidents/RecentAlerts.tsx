import { AlertTriangle, Bell } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useIncidents } from "@/hooks/useIncidents";
import { timeAgo } from "@/lib/time";

import { SeverityBadge } from "./SeverityBadge";

/** Compact list of the latest open alerts, optionally for one camera. */
export function RecentAlerts({ cameraId, limit = 5 }: { cameraId?: string; limit?: number }) {
  const q = useIncidents({ status: "active", camera_id: cameraId, page_size: limit });
  if (q.isPending) return <Skeleton className="h-24" />;
  if (q.isError)
    return (
      <p role="alert" className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <AlertTriangle className="size-4 text-destructive" aria-hidden="true" /> Alerts could not be loaded.
        <Button variant="link" size="sm" className="h-auto p-0" onClick={() => void q.refetch()}>
          Try again
        </Button>
      </p>
    );
  if (q.data.items.length === 0)
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Bell className="size-4" aria-hidden="true" /> No open alerts.
      </p>
    );
  return (
    <ul className="space-y-2">
      {q.data.items.map((i) => (
        <li key={i.id}>
          <Link
            to={`/incidents/${i.id}`}
            className="flex items-start justify-between gap-2 rounded-md p-1.5 text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
          >
            <span className="min-w-0">
              <span className="block truncate font-medium">{i.title}</span>
              <span className="block truncate text-xs text-muted-foreground">
                {cameraId ? i.zone_name ?? "No zone" : i.camera_name} · {timeAgo(i.detected_at)}
              </span>
            </span>
            <SeverityBadge severity={i.severity} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
