import { AlertTriangle, Maximize, Maximize2, Minimize, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { CameraStatusBadge } from "@/components/cameras/CameraStatusBadge";
import { StreamView } from "@/components/cameras/StreamView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { Camera } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useAlertsStore } from "@/stores/alerts";
import { type WallLayout, useUiStore } from "@/stores/ui";

/** How long a tile stays flagged after its camera raises an alert. */
export const ALERT_FLAG_MS = 30_000;

const LAYOUTS: { value: WallLayout; label: string; title: string }[] = [
  { value: "auto", label: "Auto", title: "Fit to screen" },
  { value: "1", label: "1", title: "One per row" },
  { value: "2", label: "2×2", title: "Two per row" },
  { value: "3", label: "3×3", title: "Three per row" },
];

const GRID: Record<WallLayout, string> = {
  auto: "md:grid-cols-2 2xl:grid-cols-3",
  "1": "grid-cols-1",
  "2": "sm:grid-cols-2",
  "3": "sm:grid-cols-2 lg:grid-cols-3",
};

/** Cameras with an alert in the last ALERT_FLAG_MS, mapped to that alert's title. Re-checks every few seconds. */
function useRecentAlertByCamera(): Map<string, string> {
  const recent = useAlertsStore((s) => s.recent);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5_000);
    return () => clearInterval(t);
  }, []);
  const out = new Map<string, string>();
  for (const a of recent) {
    if (now - new Date(a.receivedAt).getTime() <= ALERT_FLAG_MS && !out.has(a.camera_id)) out.set(a.camera_id, a.title);
  }
  return out;
}

/** Live camera grid with a layout picker and a full-screen "video wall" mode. */
export function CameraWall({ cameras }: { cameras: Camera[] }) {
  const layout = useUiStore((s) => s.wallLayout);
  const setLayout = useUiStore((s) => s.setWallLayout);
  const wallRef = useRef<HTMLDivElement>(null);
  const [full, setFull] = useState(false);
  const flagged = useRecentAlertByCamera();

  useEffect(() => {
    const onChange = () => setFull(document.fullscreenElement === wallRef.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  const toggleFull = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void wallRef.current?.requestFullscreen?.();
  };
  const canFull = typeof document !== "undefined" && !!document.fullscreenEnabled;
  // Full screen is a video wall: every camera fits on one screen, no scrolling.
  const cols = layout === "auto" ? Math.ceil(Math.sqrt(cameras.length)) : Number(layout);
  const rows = Math.max(1, Math.ceil(cameras.length / cols));
  const wallGrid = full
    ? {
        gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
        gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
        height: "calc(100vh - 5rem)",
      }
    : undefined;

  return (
    <div
      ref={wallRef}
      className={cn("space-y-4", full && "bg-neutral-950 p-4 text-neutral-100")}
      data-testid="camera-wall"
    >
      <div className="flex flex-wrap items-center gap-3">
        <div role="radiogroup" aria-label="Grid layout" className="inline-flex rounded-lg border bg-card p-0.5">
          {LAYOUTS.map((l) => (
            <button
              key={l.value}
              type="button"
              role="radio"
              aria-checked={layout === l.value}
              title={l.title}
              onClick={() => setLayout(l.value)}
              className={cn(
                "rounded-md px-3 py-1 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-ring",
                layout === l.value ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {l.label}
            </button>
          ))}
        </div>
        <span className={cn("text-sm", full ? "text-neutral-400" : "text-muted-foreground")}>
          {cameras.length} camera{cameras.length === 1 ? "" : "s"} live
        </span>
        {canFull && (
          <Button variant="outline" size="sm" className="ml-auto" onClick={toggleFull}>
            {full ? <Minimize /> : <Maximize />}
            {full ? "Exit full screen" : "Full screen"}
          </Button>
        )}
      </div>

      <ul className={cn("grid gap-4", full ? "gap-2" : GRID[layout])} style={wallGrid}>
        {cameras.map((c) => {
          const alert = flagged.get(c.id);
          return (
            <li key={c.id} className={cn(full && "min-h-0")}>
              <Card
                className={cn(
                  "overflow-hidden",
                  alert && "ring-2 ring-sev-high",
                  full && "h-full rounded-md border-neutral-800 bg-neutral-900 text-neutral-100",
                )}
              >
                <Link
                  to={`/live/${c.id}`}
                  className={cn("group relative block", full && "h-full")}
                  aria-label={`Open ${c.name} full size`}
                >
                  <StreamView camera={c} className={cn("rounded-none", full && "aspect-auto h-full")} />
                  {full && (
                    <span className="absolute right-2 bottom-2 rounded-md bg-black/70 px-2 py-1 text-xs font-medium text-white">
                      {c.name}
                      {c.status.state === "online" && ` · ${c.status.people} in view`}
                    </span>
                  )}
                  {alert && (
                    <span className="absolute top-2 left-2 inline-flex max-w-[80%] items-center gap-1 rounded-md bg-black/70 px-2 py-1 text-xs font-medium text-white">
                      <AlertTriangle className="size-3.5 shrink-0 text-sev-high" aria-hidden="true" />
                      <span className="truncate">New alert: {alert}</span>
                    </span>
                  )}
                  <span className="absolute top-2 right-2 rounded-md bg-black/60 p-1.5 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                    <Maximize2 className="size-4" aria-hidden="true" />
                  </span>
                </Link>
                <div className={cn("flex items-center gap-3 px-4 py-3", full && "hidden")}>
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 truncate text-sm font-medium">
                      {c.name}
                      {c.is_demo && <Badge variant="muted">Demo</Badge>}
                    </p>
                    <CameraStatusBadge status={c.status} showFps />
                  </div>
                  {c.status.state === "online" && (
                    <span
                      className="flex items-center gap-1 text-sm text-muted-foreground"
                      title="People in view"
                    >
                      <Users className="size-4" aria-hidden="true" />
                      {c.status.people}
                      <span className="sr-only">people in view</span>
                    </span>
                  )}
                </div>
              </Card>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
