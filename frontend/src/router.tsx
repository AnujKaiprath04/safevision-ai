import { createBrowserRouter } from "react-router";

import { RedirectIfAuthed, RequireAuth, RequireRole } from "@/components/auth/Guards";
import { AppShell } from "@/components/layout/AppShell";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { AuditLogPage } from "@/pages/AuditLogPage";
import { CamerasPage } from "@/pages/CamerasPage";
import { CopilotPage } from "@/pages/CopilotPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { IncidentDetailPage } from "@/pages/IncidentDetailPage";
import { IncidentsPage } from "@/pages/IncidentsPage";
import { LandingPage } from "@/pages/LandingPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { LiveCameraPage } from "@/pages/LiveCameraPage";
import { LivePage } from "@/pages/LivePage";
import { LoginPage } from "@/pages/LoginPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { HandoverPage } from "@/pages/HandoverPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { ForbiddenPage, NotFoundPage } from "@/pages/StatusPages";
import { UsersPage } from "@/pages/UsersPage";
import { VideoAnalysisPage } from "@/pages/VideoAnalysisPage";
import { VideoJobPage } from "@/pages/VideoJobPage";
import { ZoneEditorPage } from "@/pages/ZoneEditorPage";

export const routes = [
  { path: "/", element: <LandingPage /> },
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
          { path: "/handover", element: <HandoverPage /> },
          { path: "/copilot", element: <CopilotPage /> },
          { path: "/video", element: <VideoAnalysisPage /> },
          { path: "/video/:jobId", element: <VideoJobPage /> },
          { path: "/settings", element: <SettingsPage /> },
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
              { path: "/audit", element: <AuditLogPage /> },
            ],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];

export const router = createBrowserRouter(routes);
