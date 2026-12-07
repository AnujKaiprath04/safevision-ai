import { createBrowserRouter, Navigate } from "react-router";

import { RedirectIfAuthed, RequireAuth, RequireRole } from "@/components/auth/Guards";
import { AppShell } from "@/components/layout/AppShell";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { CamerasPage } from "@/pages/CamerasPage";
import { CopilotPage } from "@/pages/CopilotPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { IncidentDetailPage } from "@/pages/IncidentDetailPage";
import { IncidentsPage } from "@/pages/IncidentsPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { LiveCameraPage } from "@/pages/LiveCameraPage";
import { LivePage } from "@/pages/LivePage";
import { LoginPage } from "@/pages/LoginPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { ForbiddenPage, NotFoundPage } from "@/pages/StatusPages";
import { UsersPage } from "@/pages/UsersPage";
import { ZoneEditorPage } from "@/pages/ZoneEditorPage";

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
          { path: "/live", element: <LivePage /> },
          { path: "/live/:cameraId", element: <LiveCameraPage /> },
          { path: "/incidents", element: <IncidentsPage /> },
          { path: "/incidents/:incidentId", element: <IncidentDetailPage /> },
          { path: "/copilot", element: <CopilotPage /> },
          { path: "/403", element: <ForbiddenPage /> },
          {
            element: <RequireRole roles={["admin", "manager"]} />,
            children: [
              { path: "/analytics", element: <AnalyticsPage /> },
              { path: "/reports", element: <ReportsPage /> },
            ],
          },
          {
            element: <RequireRole roles={["admin"]} />,
            children: [
              { path: "/users", element: <UsersPage /> },
              { path: "/cameras", element: <CamerasPage /> },
              { path: "/cameras/:cameraId/zones", element: <ZoneEditorPage /> },
            ],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];

export const router = createBrowserRouter(routes);
