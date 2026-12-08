import { Toaster as Sonner, type ToasterProps } from "sonner";

import { useUiStore } from "@/stores/ui";

/** App-wide toast container that follows the selected theme. */
export function Toaster(props: ToasterProps) {
  const theme = useUiStore((s) => s.theme);
  return (
    <Sonner
      theme={theme}
      position="bottom-right"
      visibleToasts={3}
      richColors={false}
      closeButton
      toastOptions={{ classNames: { toast: "!rounded-xl" } }}
      {...props}
    />
  );
}
