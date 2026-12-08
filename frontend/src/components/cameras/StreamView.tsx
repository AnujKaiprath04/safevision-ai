import { CameraOff, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { authedMediaUrl, refreshSession } from "@/lib/api";
import type { Camera } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

/**
 * Live annotated video. The browser renders the MJPEG stream natively in an <img>.
 * If the stream breaks (camera dropped, token expired) we refresh the session and
 * reconnect after a short pause.
 */
export function StreamView({ camera, className }: { camera: Camera; className?: string }) {
  const token = useAuthStore((s) => s.accessToken);
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [broken, setBroken] = useState(false);
  const online = camera.status.state === "online";

  useEffect(() => {
    if (!broken) return;
    const t = setTimeout(async () => {
      await refreshSession();
      setBroken(false);
      setLoaded(false);
      setAttempt((a) => a + 1);
    }, 3000);
    return () => clearTimeout(t);
  }, [broken]);

  return (
    <div className={cn("relative aspect-video w-full overflow-hidden rounded-2xl bg-neutral-900 shadow-xl ring-1 ring-black/5 dark:ring-white/10", className)}>
      {online && !broken && token && (
        <img
          key={`${attempt}-${token}`}
          src={authedMediaUrl(`/cameras/${camera.id}/stream`, { n: attempt })}
          alt={`Live view from ${camera.name}`}
          className={cn("h-full w-full object-contain transition-opacity", loaded ? "opacity-100" : "opacity-0")}
          onLoad={() => setLoaded(true)}
          onError={() => setBroken(true)}
        />
      )}
      {(!online || !loaded || broken) && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-sm text-neutral-300">
          {online && !broken ? (
            <Loader2 className="size-6 animate-spin" aria-hidden="true" />
          ) : (
            <CameraOff className="size-6" aria-hidden="true" />
          )}
          <span>
            {online && !broken
              ? "Connecting…"
              : camera.status.state === "disabled"
                ? "Camera is turned off"
                : camera.status.message || "Waiting for video"}
          </span>
        </div>
      )}
    </div>
  );
}
