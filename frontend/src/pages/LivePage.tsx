import { Camera as CameraIcon, Maximize2, Users } from "lucide-react";
import { Link } from "react-router";

import { CameraStatusBadge } from "@/components/cameras/CameraStatusBadge";
import { StreamView } from "@/components/cameras/StreamView";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCameras } from "@/hooks/useCameras";
import { useAuthStore } from "@/stores/auth";

export function LivePage() {
  const cameras = useCameras({ poll: true });
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");
  const list = cameras.data?.filter((c) => c.enabled) ?? [];
  const off = (cameras.data?.length ?? 0) - list.length;

  return (
    <>
      <PageHeader
        title="Live monitoring"
        description="Boxes show people and safety gear the system can see. Missing gear is labelled in red."
        actions={
          isAdmin && (
            <Button asChild variant="outline">
              <Link to="/cameras">Manage cameras</Link>
            </Button>
          )
        }
      />
      {cameras.isPending ? (
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3" role="status" aria-label="Loading cameras">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="aspect-video" />
          ))}
        </div>
      ) : cameras.isError ? (
        <ErrorState error={cameras.error} onRetry={() => cameras.refetch()} />
      ) : list.length === 0 ? (
        <EmptyState
          icon={CameraIcon}
          title={cameras.data.length ? "All cameras are turned off" : "No cameras yet"}
          description={isAdmin ? "Add or turn on a camera to start monitoring." : "Ask your admin to connect a camera."}
          action={
            isAdmin && (
              <Button asChild>
                <Link to="/cameras">Go to cameras</Link>
              </Button>
            )
          }
        />
      ) : (
        <>
          <ul className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
            {list.map((c) => (
              <li key={c.id}>
                <Card className="overflow-hidden">
                  <Link to={`/live/${c.id}`} className="group relative block" aria-label={`Open ${c.name} full size`}>
                    <StreamView camera={c} className="rounded-none" />
                    <span className="absolute top-2 right-2 rounded-md bg-black/60 p-1.5 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                      <Maximize2 className="size-4" aria-hidden="true" />
                    </span>
                  </Link>
                  <div className="flex items-center gap-3 px-4 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-2 truncate text-sm font-medium">
                        {c.name}
                        {c.is_demo && <Badge variant="muted">Demo</Badge>}
                      </p>
                      <CameraStatusBadge status={c.status} showFps />
                    </div>
                    {c.status.state === "online" && (
                      <span className="flex items-center gap-1 text-sm text-muted-foreground" title="People in view">
                        <Users className="size-4" aria-hidden="true" />
                        {c.status.people}
                        <span className="sr-only">people in view</span>
                      </span>
                    )}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
          {off > 0 && (
            <p className="mt-4 text-sm text-muted-foreground">
              {off} camera{off === 1 ? " is" : "s are"} turned off and not shown.
            </p>
          )}
        </>
      )}
    </>
  );
}
