import { Camera, CheckCircle2, CircleDashed, ShieldCheck } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CURRENT_PHASE } from "@/config/nav";
import { ROLE_LABELS } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

// What each build phase unlocks, shown so the demo audience knows what is live.
const ROADMAP = [
  { phase: 1, label: "Sign-in, roles and user management" },
  { phase: 2, label: "Cameras, zones and live detection" },
  { phase: 3, label: "Real-time alerts with explanations" },
  { phase: 4, label: "Analytics and compliance trends" },
  { phase: 5, label: "Safety Copilot and PDF reports" },
  { phase: 6, label: "Video analysis, settings and audit log" },
];

/**
 * Phase 1 dashboard. KPIs arrive with analytics in Phase 4; until there is
 * real incident data the page shows an empty state, never placeholder numbers.
 */
export function DashboardPage() {
  const user = useAuthStore((s) => s.user)!;
  const isAdmin = user.role === "admin";
  return (
    <>
      <PageHeader
        title={`Welcome, ${user.name.split(" ")[0]}`}
        description={`Signed in as ${ROLE_LABELS[user.role]}.`}
        actions={
          isAdmin && (
            <Button asChild>
              <Link to="/users">Manage users</Link>
            </Button>
          )
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <EmptyState
            icon={Camera}
            title="No cameras connected yet"
            description={
              isAdmin
                ? "Once cameras are added, this page shows compliance, open alerts and today's incidents. Camera setup is the next part of the build."
                : "Once your admin connects cameras, this page shows compliance, open alerts and today's incidents."
            }
          />
        </div>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-primary" aria-hidden="true" /> What's ready
            </CardTitle>
            <CardDescription>SafeVision AI is being built in phases.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-3">
              {ROADMAP.map((r) => {
                const done = r.phase <= CURRENT_PHASE;
                return (
                  <li key={r.phase} className="flex items-start gap-2 text-sm">
                    {done ? (
                      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
                    ) : (
                      <CircleDashed className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    )}
                    <span className={done ? "" : "text-muted-foreground"}>
                      {r.label}
                      <span className="sr-only">{done ? " (ready)" : " (coming soon)"}</span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
