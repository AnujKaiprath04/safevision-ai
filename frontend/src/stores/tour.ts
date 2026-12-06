import { create } from "zustand";

interface TourState {
  /** Set when the user asks to see the tour again from the account menu. */
  restarted: boolean;
  /** Hides the tour for this session once it is finished or skipped, even before the server confirms. */
  dismissed: boolean;
  restart: () => void;
  dismiss: () => void;
}

export const useTourStore = create<TourState>()((set) => ({
  restarted: false,
  dismissed: false,
  restart: () => set({ restarted: true, dismissed: false }),
  dismiss: () => set({ restarted: false, dismissed: true }),
}));
