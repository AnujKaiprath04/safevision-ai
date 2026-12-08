import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Theme = "light" | "dark" | "system";
/** Camera grid on Live monitoring: "auto" fits the screen, a number is the column count. */
export type WallLayout = "auto" | "1" | "2" | "3";

interface UiState {
  theme: Theme;
  sidebarCollapsed: boolean;
  wallLayout: WallLayout;
  setTheme: (t: Theme) => void;
  toggleSidebar: () => void;
  setWallLayout: (l: WallLayout) => void;
}

export function applyTheme(theme: Theme) {
  const dark =
    theme === "dark" || (theme === "system" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", !!dark);
}

/** UI preferences, saved in localStorage (key "sv-ui"). */
export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      theme: "system",
      sidebarCollapsed: false,
      wallLayout: "auto",
      setTheme: (theme) => {
        applyTheme(theme);
        set({ theme });
      },
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setWallLayout: (wallLayout) => set({ wallLayout }),
    }),
    { name: "sv-ui" },
  ),
);
