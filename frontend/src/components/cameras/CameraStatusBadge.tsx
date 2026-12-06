import { AlertCircle, CircleDot, Loader2, PauseCircle, WifiOff } from "lucide-react";

import { cn } from "@/lib/utils";
import type { CameraStatus } from "@/lib/types";

// Camera status uses the accent and neutral greys. Red/amber/green stay reserved for alert severity.
const STATES: Record<CameraStatus["state"], { label: string; icon: typeof CircleDot; className: string; spin?: boolean }> = {
  online: { label: "Live", icon: CircleDot, className: "text-primary" },
  starting: { label: "Starting", icon: Loader2, className: "text-muted-foreground", spin: true },
  reconnecting: { label: "Reconnecting", icon: Loader2, className: "text-muted-foreground", spin: true },
  offline: { label: "Offline", icon: WifiOff, className: "text-muted-foreground" },
  disabled: { label: "Turned off", icon: PauseCircle, className: "text-muted-foreground" },
  error: { label: "Error", icon: AlertCircle, className: "text-destructive" },
};

export function CameraStatusBadge({ status, showFps = false }: { status: CameraStatus; showFps?: boolean }) {
  const s = STATES[status.state] ?? STATES.offline;
  const Icon = s.icon;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium", s.className)} title={status.message ?? undefined}>
      <Icon className={cn("size-3.5", s.spin && "animate-spin")} aria-hidden="true" />
      {s.label}
      {showFps && status.state === "online" && <span className="text-muted-foreground">· {status.fps.toFixed(1)} FPS</span>}
    </span>
  );
}
