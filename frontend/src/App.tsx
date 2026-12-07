import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { RouterProvider } from "react-router";

import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { refreshSession } from "@/lib/api";
import { queryClient } from "@/lib/queryClient";
import { router } from "@/router";
import { applyTheme, useUiStore } from "@/stores/ui";

export default function App() {
  const theme = useUiStore((s) => s.theme);

  // Restore the session from the refresh cookie once on load.
  useEffect(() => {
    void refreshSession();
  }, []);

  // Follow the OS setting live when the theme is "system".
  useEffect(() => {
    applyTheme(theme);
    if (theme !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => applyTheme("system");
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [theme]);

  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={300}>
        <RouterProvider router={router} />
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
