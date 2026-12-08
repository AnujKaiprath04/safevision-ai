import * as React from "react";

import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, type, ...props }, ref) => (
    <input
      ref={ref}
      type={type}
      className={cn(
        "flex h-9 w-full min-w-0 rounded-xl border border-input bg-white/60 backdrop-blur-md dark:bg-white/5 px-3 py-1 text-sm shadow-xs transition-[color,box-shadow,border-color] focus-visible:border-primary/50 focus-visible:shadow-[0_0_0_4px] focus-visible:shadow-primary/15 placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring",
        className,
      )}
      {...props}
    />
  ),
);
Input.displayName = "Input";
