import { createBrowserRouter, Navigate } from "react-router";

import { RedirectIfAuthed, RequireAuth, RequireRole } from "@/components/auth/Guards";
import { AppShell } from "@/components/layout/AppShell";
import { DashboardPage } from "@/pages/DashboardPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { LoginPage } from "@/pages/LoginPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { ForbiddenPage, NotFoundPage } from "@/pages/StatusPages";
import { UsersPage } from "@/pages/UsersPage";

export const routes = [
  // The public landing page arrives in Phase 6; until then "/" goes to the app.
  { path: "/", element: <Navigate to="/dashboard" replace /> },
  { path: "/login", element: <RedirectIfAuthed><LoginPage /></RedirectIfAuthed> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppShell />,
        children: [
          { path: "/dashboard", element: <DashboardPage /> },
          { path: "/403", element: <ForbiddenPage /> },
          {
            element: <RequireRole roles={["admin"]} />,
            children: [{ path: "/users", element: <UsersPage /> }],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];

export const router = createBrowserRouter(routes);
