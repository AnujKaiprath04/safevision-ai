import { Camera as CameraIcon, MapPin, MoreHorizontal, Pencil, Plus, Power, Shapes, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { CameraStatusBadge } from "@/components/cameras/CameraStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { useCameras, useDeleteCamera, useSaveCamera } from "@/hooks/useCameras";
import { type Camera, SOURCE_LABELS } from "@/lib/types";

import { CameraFormDialog } from "./CameraFormDialog";

export function CamerasPage() {
  const cameras = useCameras({ poll: true });
  const save = useSaveCamera();
  const remove = useDeleteCamera();
  const navigate = useNavigate();
  const [form, setForm] = useState<{ open: boolean; camera: Camera | null }>({ open: false, camera: null });
  const [deleting, setDeleting] = useState<Camera | null>(null);

  const toggle = (c: Camera) =>
    save.mutate(
      { id: c.id, enabled: !c.enabled },
      { onSuccess: () => toast.success(c.enabled ? `${c.name} turned off` : `${c.name} turned on`), onError: (e) => toast.error(e.message) },
    );

  return (
    <>
      <PageHeader
        title="Cameras & zones"
        description="Connect cameras and mark the areas that need safety gear or are off-limits."
        actions={
          <Button onClick={() => setForm({ open: true, camera: null })}>
            <Plus /> Add camera
          </Button>
        }
      />
      {cameras.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" role="status" aria-label="Loading cameras">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-40" />
          ))}
        </div>
      ) : cameras.isError ? (
        <ErrorState error={cameras.error} onRetry={() => cameras.refetch()} />
      ) : cameras.data.length === 0 ? (
        <EmptyState
          icon={CameraIcon}
          title="No cameras yet"
          description="Add an IP camera, a phone stream or a video file. Run the seed script to add a demo camera."
          action={
            <Button onClick={() => setForm({ open: true, camera: null })}>
              <Plus /> Add camera
            </Button>
          }
        />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {cameras.data.map((c) => (
            <li key={c.id}>
              <Card className="flex h-full flex-col">
                <CardContent className="flex flex-1 flex-col gap-3 pt-6">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 space-y-1">
                      <h2 className="flex items-center gap-2 truncate font-semibold">
                        {c.name}
                        {c.is_demo && <Badge variant="muted">Demo</Badge>}
                      </h2>
                      {c.location && (
                        <p className="flex items-center gap-1 truncate text-sm text-muted-foreground">
                          <MapPin className="size-3.5 shrink-0" aria-hidden="true" /> {c.location}
                        </p>
                      )}
                    </div>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon" aria-label={`Actions for ${c.name}`}>
                          <MoreHorizontal />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => setForm({ open: true, camera: c })}>
                          <Pencil /> Edit
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => navigate(`/cameras/${c.id}/zones`)}>
                          <Shapes /> Edit zones
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => toggle(c)}>
                          <Power /> {c.enabled ? "Turn off" : "Turn on"}
                        </DropdownMenuItem>
                        <DropdownMenuSeparator />
                        <DropdownMenuItem onSelect={() => setDeleting(c)} className="text-destructive focus:text-destructive">
                          <Trash2 /> Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </div>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                    <dt className="text-muted-foreground">Status</dt>
                    <dd>
                      <CameraStatusBadge status={c.status} showFps />
                    </dd>
                    <dt className="text-muted-foreground">Source</dt>
                    <dd className="truncate" title={c.source_display}>
                      {SOURCE_LABELS[c.source_type]}
                    </dd>
                    <dt className="text-muted-foreground">Zones</dt>
                    <dd>{c.zone_count === 0 ? "None yet" : c.zone_count}</dd>
                  </dl>
                  {c.status.state === "error" || c.status.state === "reconnecting" ? (
                    <p className="text-xs text-muted-foreground">{c.status.message}</p>
                  ) : null}
                  <div className="mt-auto flex gap-2 pt-2">
                    <Button asChild variant="outline" size="sm" className="flex-1">
                      <Link to={`/cameras/${c.id}/zones`}>
                        <Shapes /> {c.zone_count ? "Edit zones" : "Draw zones"}
                      </Link>
                    </Button>
                    <Button asChild variant="outline" size="sm" className="flex-1">
                      <Link to={`/live/${c.id}`}>Watch</Link>
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
      <CameraFormDialog open={form.open} camera={form.camera} onOpenChange={(open) => setForm((f) => ({ ...f, open }))} />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={`Delete ${deleting?.name ?? "camera"}?`}
        description="Its zones are deleted too, and an uploaded video is removed. This can't be undone."
        confirmLabel="Delete camera"
        pending={remove.isPending}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success(`${deleting.name} deleted`);
              setDeleting(null);
            },
            onError: (e) => toast.error(e.message),
          })
        }
      />
    </>
  );
}
