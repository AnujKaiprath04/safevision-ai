import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { IncidentEvent } from "@/lib/types";

export type AlertItem = IncidentEvent["incident"] & { receivedAt: string };
export type SocketState = "connecting" | "live" | "offline";

interface AlertsState {
  /** Newest first, at most 20. Only what arrived while this tab was open. */
  recent: AlertItem[];
  unread: number;
  soundOn: boolean;
  socket: SocketState;
  push: (a: AlertItem) => void;
  update: (a: Partial<AlertItem> & { id: string }) => void;
  markRead: () => void;
  setSound: (on: boolean) => void;
  setSocket: (s: SocketState) => void;
}

export const useAlertsStore = create<AlertsState>()(
  persist(
    (set) => ({
      recent: [],
      unread: 0,
      soundOn: true,
      socket: "connecting",
      push: (a) => set((s) => ({ recent: [a, ...s.recent.filter((r) => r.id !== a.id)].slice(0, 20), unread: s.unread + 1 })),
      update: (a) => set((s) => ({ recent: s.recent.map((r) => (r.id === a.id ? { ...r, ...a } : r)) })),
      markRead: () => set({ unread: 0 }),
      setSound: (soundOn) => set({ soundOn }),
      setSocket: (socket) => set({ socket }),
    }),
    // Only the sound preference survives a reload; alerts come from the server.
    { name: "sv-alerts", partialize: (s) => ({ soundOn: s.soundOn }) },
  ),
);
