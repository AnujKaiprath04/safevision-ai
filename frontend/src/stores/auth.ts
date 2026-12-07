import { create } from "zustand";

import type { Role, User } from "@/lib/types";

/**
 * Auth state. The access token lives ONLY in memory (never localStorage), so
 * a malicious script cannot read a long-lived credential. On page reload the
 * app restores the session through the httpOnly refresh cookie.
 */
interface AuthState {
  accessToken: string | null;
  user: User | null;
  /** "loading" until the first refresh attempt finishes on app start. */
  status: "loading" | "authenticated" | "anonymous";
  setSession: (token: string, user: User) => void;
  setUser: (user: User) => void;
  clear: () => void;
  hasRole: (...roles: Role[]) => boolean;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  accessToken: null,
  user: null,
  status: "loading",
  setSession: (accessToken, user) => set({ accessToken, user, status: "authenticated" }),
  setUser: (user) => set({ user }),
  clear: () => set({ accessToken: null, user: null, status: "anonymous" }),
  hasRole: (...roles) => {
    const u = get().user;
    return !!u && roles.includes(u.role);
  },
}));
