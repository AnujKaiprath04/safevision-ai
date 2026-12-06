import { ArrowLeft, Shapes } from "lucide-react";
import { Link, useParams } from "react-router";

import { CameraStatusBadge } from "@/components/cameras/CameraStatusBadge";
import { StreamView } from "@/components/cameras/StreamView";
import { RecentAlerts } from "@/components/incidents/RecentAlerts";
import { PageHeader } from "@/components/layout/PageHeader";
import { ErrorState } from "@/components/states/ErrorState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useCamera, useZones } from "@/hooks/useCameras";
import { formatDateTime } from "@/lib/format";
import { ZONE_TYPE_LABELS } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

const LEGEND = [
  { swatch: "bg-[oklch(0.55_0.2_264)]", label: "Person (with tracking number)" },
  { swatch: "bg-[oklch(0.55_0.15_145)]", label: "Safety gear detected" },
  { swatch: "bg-[oklch(0.55_0.2_27)]", label: "Missing safety gear (NO HELMET, NO VEST...)" },
];

export function LiveCameraPage() {
  const { cameraId = "" } = useParams();
  const camera = useCamera(cameraId, { poll: true });
  const zones = useZones(cameraId);
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");

  if (camera.isError) return <ErrorState error={camera.error} onRetry={() => camera.refetch()} />;
  const c = camera.data;

  return (
    <>
      <PageHeader
        title={c?.name ?? "Camera"}
        description={c?.location || undefined}
        actions={
          <>
            <Button asChild variant="outline">
              <Link to="/live">
                <ArrowLeft /> All cameras
              </Link>
            </Button>
            {isAdmin && (
              <Button asChild>
                <Link to={`/cameras/${cameraId}/zones`}>
                  <Shapes /> Edit zones
                </Link>
              </Button>
            )}
          </>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_18rem]">
        {c ? <StreamView camera={c} /> : <Skeleton className="aspect-video" />}
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Open alerts</CardTitle>
            </CardHeader>
            <CardContent>
              <RecentAlerts cameraId={cameraId} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Status</CardTitle>
            </CardHeader>
            <CardContent>
              {c ? (
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                  <dt className="text-muted-foreground">State</dt>
                  <dd>
                    <CameraStatusBadge status={c.status} />
                  </dd>
                  <dt className="text-muted-foreground">
                    <Tooltip>
                      <TooltipTrigger className="underline decoration-dotted underline-offset-4">Speed</TooltipTrigger>
                      <TooltipContent>Frames analysed per second. Target: {c.fps_target}.</TooltipContent>
                    </Tooltip>
                  </dt>
                  <dd>{c.status.state === "online" ? `${c.status.fps.toFixed(1)} FPS` : "–"}</dd>
                  <dt className="text-muted-foreground">People in view</dt>
                  <dd>{c.status.state === "online" ? c.status.people : "–"}</dd>
                  <dt className="text-muted-foreground">
                    <Tooltip>
                      <TooltipTrigger className="underline decoration-dotted underline-offset-4">Model</TooltipTrigger>
                      <TooltipContent>The AI model that finds people and safety gear in the video.</TooltipContent>
                    </Tooltip>
                  </dt>
                  <dd className="truncate">{c.status.model ?? "–"}</dd>
                  <dt className="text-muted-foreground">Last frame</dt>
                  <dd>{c.status.last_frame_at ? formatDateTime(c.status.last_frame_at) : "–"}</dd>
                </dl>
              ) : (
                <Skeleton className="h-32" />
              )}
              {c?.status.message && c.status.state !== "online" && <p className="mt-3 text-xs text-muted-foreground">{c.status.message}</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>What the boxes mean</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2 text-sm">
                {LEGEND.map((l) => (
                  <li key={l.label} className="flex items-center gap-2">
                    <span className={`size-3 shrink-0 rounded-sm ${l.swatch}`} aria-hidden="true" /> {l.label}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Zones</CardTitle>
            </CardHeader>
            <CardContent>
              {zones.data?.length ? (
                <ul className="space-y-1 text-sm">
                  {zones.data.map((z) => (
                    <li key={z.id} className="flex justify-between gap-2">
                      <span className="truncate">{z.name}</span>
                      <span className="shrink-0 text-muted-foreground">{z.active ? ZONE_TYPE_LABELS[z.zone_type] : "Paused"}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No zones on this camera.</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
