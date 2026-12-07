import type { ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router";

import type { Role } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

import { FullPageSpinner } from "./FullPageSpinner";

/** Only signed-in users get past this. Others go to /login and come back afterwards. */
export function RequireAuth({ children }: { children?: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();
  if (status === "loading") return <FullPageSpinner />;
  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return children ?? <Outlet />;
}

/** Only the listed roles see the page; everyone else gets the 403 page. */
export function RequireRole({ roles, children }: { roles: Role[]; children?: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  if (!user || !roles.includes(user.role)) return <Navigate to="/403" replace />;
  return children ?? <Outlet />;
}

/** Signed-in users who open /login are sent to the dashboard. */
export function RedirectIfAuthed({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  if (status === "loading") return <FullPageSpinner />;
  if (status === "authenticated") return <Navigate to="/dashboard" replace />;
  return children;
}
