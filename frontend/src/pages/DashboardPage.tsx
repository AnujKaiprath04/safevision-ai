import { Camera, CheckCircle2, CircleDashed, MonitorPlay, ShieldCheck, Users } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CURRENT_PHASE } from "@/config/nav";
import { useCameras } from "@/hooks/useCameras";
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
 * Dashboard. Incident KPIs arrive with analytics in Phase 4; until then the page
 * shows live camera numbers (real data) and never placeholder figures.
 */
function CameraSummary({ isAdmin }: { isAdmin: boolean }) {
  const cameras = useCameras({ poll: true });
  if (cameras.isPending) return <Skeleton className="h-40" />;
  const list = cameras.data ?? [];
  if (list.length === 0) {
    return (
      <EmptyState
        icon={Camera}
        title="No cameras connected yet"
        description={
          isAdmin
            ? "Add a camera to start monitoring. Compliance and alert numbers appear here once incidents are recorded."
            : "Once your admin connects cameras, this page shows compliance, open alerts and today's incidents."
        }
        action={
          isAdmin && (
            <Button asChild>
              <Link to="/cameras">Add a camera</Link>
            </Button>
          )
        }
      />
    );
  }
  const online = list.filter((c) => c.status.state === "online");
  const people = online.reduce((n, c) => n + c.status.people, 0);
  const stats = [
    { label: "Cameras live", value: `${online.length} of ${list.length}`, icon: MonitorPlay },
    { label: "People in view now", value: String(people), icon: Users },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Right now</CardTitle>
        <CardDescription>Updates every few seconds.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="grid gap-4 sm:grid-cols-2">
          {stats.map((s) => (
            <div key={s.label} className="rounded-md border p-4">
              <dt className="flex items-center gap-2 text-sm text-muted-foreground">
                <s.icon className="size-4" aria-hidden="true" /> {s.label}
              </dt>
              <dd className="mt-1 text-2xl font-semibold">{s.value}</dd>
            </div>
          ))}
        </dl>
        <Button asChild variant="outline">
          <Link to="/live">Open live monitoring</Link>
        </Button>
      </CardContent>
    </Card>
  );
}

export function DashboardPage() {
  const user = useAuthStore((s) => s.user)!;
  const isAdmin = user.role === "admin";
  return (
    <>
      <PageHeader
        title={`Welcome, ${user.name.split(" ")[0]}`}
        description={`Signed in as ${ROLE_LABELS[user.role]}.`}
        actions={
          <Button asChild>
            <Link to="/live">Live monitoring</Link>
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <CameraSummary isAdmin={isAdmin} />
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
