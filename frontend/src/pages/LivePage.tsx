import { Camera as CameraIcon } from "lucide-react";
import { Link } from "react-router";

import { CameraWall } from "@/components/cameras/CameraWall";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { Button } from "@/components/ui/button";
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
          <CameraWall cameras={list} />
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
