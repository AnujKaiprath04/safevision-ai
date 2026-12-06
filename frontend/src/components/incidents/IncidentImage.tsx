import { ImageOff } from "lucide-react";
import { useState } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { authedMediaUrl } from "@/lib/api";
import { cn } from "@/lib/utils";

export type ImageKind = "snapshot" | "heatmap";

/** Snapshot or heatmap of an incident, with loading and error states. */
export function IncidentImage({ id, kind, alt, version }: { id: string; kind: ImageKind; alt: string; version?: string }) {
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const src = authedMediaUrl(`/incidents/${id}/image/${kind}`, version ? { v: version } : {});
  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-md bg-muted">
      {state === "loading" && <Skeleton className="absolute inset-0" />}
      {state === "error" ? (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
          <ImageOff className="size-6" aria-hidden="true" />
          {kind === "heatmap" ? "The heatmap is still being made, or failed." : "The snapshot could not be loaded."}
        </div>
      ) : (
        <img
          key={src}
          src={src}
          alt={alt}
          className={cn("size-full object-contain transition-opacity", state === "ok" ? "opacity-100" : "opacity-0")}
          onLoad={() => setState("ok")}
          onError={() => setState("error")}
        />
      )}
    </div>
  );
}
