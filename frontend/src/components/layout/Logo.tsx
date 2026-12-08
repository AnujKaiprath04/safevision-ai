import { ShieldCheck } from "lucide-react";

import { cn } from "@/lib/utils";

export function Logo({ collapsed = false, className }: { collapsed?: boolean; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2 font-semibold", className)}>
      <span className="bg-primary flex size-9 items-center justify-center rounded-xl text-primary-foreground">
        <ShieldCheck className="size-5" aria-hidden="true" />
      </span>
      {!collapsed && <span className="text-base tracking-tight">SafeVision AI</span>}
    </div>
  );
}
