import { ArrowLeft, Eye, EyeOff, ImageOff, Loader2, Pencil, RefreshCw, Shapes, Trash2, Undo2, X } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";

import { CameraStatusBadge } from "@/components/cameras/CameraStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/layout/PageHeader";
import { ErrorState } from "@/components/states/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useCamera, useDeleteZone, useSaveZone, useZones } from "@/hooks/useCameras";
import { authedMediaUrl } from "@/lib/api";
import { polygonProblem, toNormalised } from "@/lib/geometry";
import {
  CRITICALITY_LABELS,
  type Point,
  PPE_LABELS,
  type PPEItem,
  type Zone,
  ZONE_TYPE_LABELS,
  type ZoneType,
} from "@/lib/types";
import { cn } from "@/lib/utils";

import { FormField } from "./FormField";

interface Draft {
  id?: string; // set when editing an existing zone
  name: string;
  zone_type: ZoneType;
  criticality: string;
  required_ppe: PPEItem[];
  polygon: Point[];
}

const EMPTY: Draft = { name: "", zone_type: "ppe_required", criticality: "3", required_ppe: ["helmet", "vest"], polygon: [] };

const zoneStroke = (t: ZoneType) => (t === "restricted" ? "var(--sev-critical)" : "var(--sev-medium)");

export function ZoneEditorPage() {
  const { cameraId = "" } = useParams();
  const camera = useCamera(cameraId, { poll: true });
  const zones = useZones(cameraId);
  const save = useSaveZone(cameraId);
  const remove = useDeleteZone(cameraId);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [redrawing, setRedrawing] = useState(true);
  const [snapKey, setSnapKey] = useState(0);
  const [snapState, setSnapState] = useState<"loading" | "ok" | "missing">("loading");
  const [error, setError] = useState<string>();
  const [deleting, setDeleting] = useState<Zone | null>(null);

  const others = useMemo(() => (zones.data ?? []).filter((z) => z.id !== draft.id), [zones.data, draft.id]);
  const editing = !!draft.id;

  const addPoint = (p: Point) => {
    if (!redrawing) return;
    setError(undefined);
    setDraft((d) => ({ ...d, polygon: [...d.polygon, p] }));
  };
  const undo = () => setDraft((d) => ({ ...d, polygon: d.polygon.slice(0, -1) }));
  const reset = () => {
    setDraft(EMPTY);
    setRedrawing(true);
    setError(undefined);
  };
  const startEdit = (z: Zone) => {
    setDraft({
      id: z.id,
      name: z.name,
      zone_type: z.zone_type,
      criticality: String(z.criticality),
      required_ppe: z.required_ppe,
      polygon: z.polygon,
    });
    setRedrawing(false);
    setError(undefined);
  };

  const onCanvasKey = (e: KeyboardEvent) => {
    if ((e.key === "Backspace" || e.key === "Delete") && draft.polygon.length) {
      e.preventDefault();
      undo();
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.name.trim()) return setError("Give the zone a name.");
    const problem = polygonProblem(draft.polygon);
    if (problem) return setError(problem);
    if (draft.zone_type === "ppe_required" && draft.required_ppe.length === 0) return setError("Pick at least one item of safety gear.");
    save.mutate(
      {
        id: draft.id,
        name: draft.name.trim(),
        polygon: draft.polygon,
        zone_type: draft.zone_type,
        criticality: Number(draft.criticality),
        required_ppe: draft.zone_type === "ppe_required" ? draft.required_ppe : [],
      },
      {
        onSuccess: () => {
          toast.success(editing ? "Zone updated" : `Zone "${draft.name.trim()}" saved`);
          reset();
        },
        onError: (err) => setError(err.message),
      },
    );
  };

  if (camera.isError) return <ErrorState error={camera.error} onRetry={() => camera.refetch()} />;

  return (
    <>
      <PageHeader
        title={camera.data ? `Zones · ${camera.data.name}` : "Zones"}
        description="Click on the picture to outline an area. People standing inside it are checked against its rules."
        actions={
          <Button asChild variant="outline">
            <Link to="/cameras">
              <ArrowLeft /> All cameras
            </Link>
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div className="space-y-1">
              <CardTitle>Camera view</CardTitle>
              {camera.data && <CameraStatusBadge status={camera.data.status} />}
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSnapState("loading");
                setSnapKey((k) => k + 1);
              }}
            >
              <RefreshCw /> New picture
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            <div
              role="application"
              aria-label="Zone drawing area. Click to add a point; Backspace removes the last point."
              tabIndex={0}
              onKeyDown={onCanvasKey}
              className={cn(
                "relative aspect-video w-full overflow-hidden rounded-md bg-neutral-900 select-none",
                redrawing && snapState === "ok" && "cursor-crosshair",
              )}
              onClick={(e) => snapState === "ok" && addPoint(toNormalised(e.clientX, e.clientY, e.currentTarget.getBoundingClientRect()))}
            >
              <img
                key={snapKey}
                src={authedMediaUrl(`/cameras/${cameraId}/snapshot`, { n: snapKey })}
                alt=""
                draggable={false}
                className={cn("absolute inset-0 h-full w-full object-fill", snapState !== "ok" && "invisible")}
                onLoad={() => setSnapState("ok")}
                onError={() => setSnapState("missing")}
              />
              {snapState !== "ok" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-6 text-center text-sm text-neutral-300">
                  {snapState === "loading" ? (
                    <Loader2 className="size-6 animate-spin" aria-hidden="true" />
                  ) : (
                    <>
                      <ImageOff className="size-6" aria-hidden="true" />
                      No picture from this camera yet. Make sure it is turned on, wait a few seconds, then press "New picture".
                    </>
                  )}
                </div>
              )}
              <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true">
                {others.map((z) => (
                  <polygon
                    key={z.id}
                    points={z.polygon.map((p) => p.join(",")).join(" ")}
                    fill={zoneStroke(z.zone_type)}
                    fillOpacity={z.active ? 0.15 : 0.05}
                    stroke={zoneStroke(z.zone_type)}
                    strokeWidth={2}
                    strokeDasharray={z.active ? undefined : "6 4"}
                    vectorEffect="non-scaling-stroke"
                  />
                ))}
                {draft.polygon.length > 0 && (
                  <polygon
                    points={draft.polygon.map((p) => p.join(",")).join(" ")}
                    fill="var(--primary)"
                    fillOpacity={0.2}
                    stroke="var(--primary)"
                    strokeWidth={2.5}
                    vectorEffect="non-scaling-stroke"
                  />
                )}
              </svg>
              {/* Points as HTML so they stay round whatever the aspect ratio. */}
              {draft.polygon.map(([x, y], i) => (
                <span
                  key={i}
                  className="pointer-events-none absolute size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-primary"
                  style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
                />
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted-foreground" aria-live="polite">
                {redrawing ? `${draft.polygon.length} point${draft.polygon.length === 1 ? "" : "s"} placed` : "Shape kept. Press Redraw to change it."}
              </span>
              <div className="ml-auto flex gap-2">
                {!redrawing && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setRedrawing(true);
                      setDraft((d) => ({ ...d, polygon: [] }));
                    }}
                  >
                    <Pencil /> Redraw
                  </Button>
                )}
                <Button variant="outline" size="sm" onClick={undo} disabled={!redrawing || draft.polygon.length === 0}>
                  <Undo2 /> Undo point
                </Button>
                <Button variant="outline" size="sm" onClick={() => setDraft((d) => ({ ...d, polygon: [] }))} disabled={!redrawing || draft.polygon.length === 0}>
                  <X /> Clear
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>{editing ? "Edit zone" : "New zone"}</CardTitle>
              <CardDescription>{editing ? "Change the rules or redraw the shape." : "Outline the area on the picture, then fill this in."}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={onSubmit} noValidate className="space-y-4">
                <FormField id="z-name" label="Zone name">
                  <Input id="z-name" value={draft.name} onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))} placeholder="Loading bay" />
                </FormField>
                <FormField id="z-type" label="Rule" hint={draft.zone_type === "restricted" ? "Anyone inside triggers an alert." : "People inside must wear the gear below."}>
                  <Select value={draft.zone_type} onValueChange={(v) => setDraft((d) => ({ ...d, zone_type: v as ZoneType }))}>
                    <SelectTrigger id="z-type">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {(Object.keys(ZONE_TYPE_LABELS) as ZoneType[]).map((t) => (
                        <SelectItem key={t} value={t}>
                          {ZONE_TYPE_LABELS[t]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
                {draft.zone_type === "ppe_required" && (
                  <fieldset className="space-y-2">
                    <legend className="text-sm font-medium">Required safety gear</legend>
                    <div className="grid grid-cols-2 gap-2">
                      {(Object.keys(PPE_LABELS) as PPEItem[]).map((item) => (
                        <label key={item} className="flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            className="size-4 accent-[var(--primary)]"
                            checked={draft.required_ppe.includes(item)}
                            onChange={(e) =>
                              setDraft((d) => ({
                                ...d,
                                required_ppe: e.target.checked ? [...d.required_ppe, item] : d.required_ppe.filter((p) => p !== item),
                              }))
                            }
                          />
                          {PPE_LABELS[item]}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                )}
                <FormField id="z-crit" label="How critical is this area?" hint="Higher means alerts here are ranked as more urgent.">
                  <Select value={draft.criticality} onValueChange={(v) => setDraft((d) => ({ ...d, criticality: v }))}>
                    <SelectTrigger id="z-crit">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {[1, 2, 3, 4, 5].map((n) => (
                        <SelectItem key={n} value={String(n)}>
                          {CRITICALITY_LABELS[n]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormField>
                {error && (
                  <p role="alert" className="text-sm text-destructive">
                    {error}
                  </p>
                )}
                <div className="flex gap-2">
                  {editing && (
                    <Button type="button" variant="outline" onClick={reset}>
                      Cancel
                    </Button>
                  )}
                  <Button type="submit" className="flex-1" disabled={save.isPending}>
                    {save.isPending && <Loader2 className="animate-spin" />}
                    {editing ? "Save changes" : "Save zone"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Zones on this camera</CardTitle>
            </CardHeader>
            <CardContent>
              {zones.isPending ? (
                <Skeleton className="h-16" />
              ) : zones.isError ? (
                <ErrorState error={zones.error} onRetry={() => zones.refetch()} />
              ) : zones.data.length === 0 ? (
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Shapes className="size-4" aria-hidden="true" /> No zones yet. Draw your first one on the picture.
                </p>
              ) : (
                <ul className="divide-y">
                  {zones.data.map((z) => (
                    <li key={z.id} className={cn("flex items-center gap-2 py-2", draft.id === z.id && "font-medium")}>
                      <span className="size-3 shrink-0 rounded-sm" style={{ background: zoneStroke(z.zone_type) }} aria-hidden="true" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm">{z.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {ZONE_TYPE_LABELS[z.zone_type]} · criticality {z.criticality}
                        </p>
                      </div>
                      {!z.active && <Badge variant="muted">Paused</Badge>}
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={z.active ? `Pause ${z.name}` : `Resume ${z.name}`}
                        onClick={() => save.mutate({ id: z.id, active: !z.active })}
                      >
                        {z.active ? <EyeOff /> : <Eye />}
                      </Button>
                      <Button variant="ghost" size="icon" aria-label={`Edit ${z.name}`} onClick={() => startEdit(z)}>
                        <Pencil />
                      </Button>
                      <Button variant="ghost" size="icon" aria-label={`Delete ${z.name}`} onClick={() => setDeleting(z)}>
                        <Trash2 />
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={`Delete zone "${deleting?.name ?? ""}"?`}
        description="People in this area will no longer be checked against its rules."
        confirmLabel="Delete zone"
        pending={remove.isPending}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success("Zone deleted");
              if (draft.id === deleting.id) reset();
              setDeleting(null);
            },
          })
        }
      />
    </>
  );
}
