import { Toaster as Sonner, type ToasterProps } from "sonner";

import { useUiStore } from "@/stores/ui";

/** App-wide toast container that follows the selected theme. */
export function Toaster(props: ToasterProps) {
  const theme = useUiStore((s) => s.theme);
  return <Sonner theme={theme} position="bottom-right" visibleToasts={3} richColors={false} closeButton
      toastOptions={{
        classNames: {
          toast:
            "!rounded-2xl !border-white/60 !bg-popover !text-popover-foreground !shadow-2xl backdrop-blur-xl dark:!border-white/10",
          description: "!text-muted-foreground",
          actionButton: "!bg-accent-gradient !rounded-lg !text-primary-foreground",
        },
      }}
      {...props}
    />;
}
