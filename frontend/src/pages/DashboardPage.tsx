import { Camera, CheckCircle2, CircleDashed, MonitorPlay, ShieldCheck, Users } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/states/ErrorState";
import { Skeleton } from "@/components/ui/skeleton";
import { RecentAlerts } from "@/components/incidents/RecentAlerts";
import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { CURRENT_PHASE } from "@/config/nav";
import { useCameras } from "@/hooks/useCameras";
import { useAlertLatency, useIncidentCounts } from "@/hooks/useIncidents";
import { ROLE_LABELS, type Severity } from "@/lib/types";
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

/** Open alerts by severity, the latest few, and how fast alerts reach the browser. Real data only. */
function AlertSummary() {
  const counts = useIncidentCounts();
  const latency = useAlertLatency();
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0">
        <div>
          <CardTitle>Open alerts</CardTitle>
          <CardDescription>
            {counts.data ? `${counts.data.total} need attention · ${counts.data.today} detected today` : "Loading…"}
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" asChild>
          <Link to="/incidents">View all</Link>
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {counts.isError ? (
          <p className="text-sm text-muted-foreground">Alert counts could not be loaded.</p>
        ) : counts.data ? (
          <div className="flex flex-wrap gap-2">
            {(["critical", "high", "medium", "low"] as Severity[]).map((sev) => (
              <Link key={sev} to={`/incidents?severity=${sev}`} className="rounded-md focus-visible:outline-2 focus-visible:outline-ring">
                <SeverityBadge severity={sev} score={counts.data.by_severity[sev]} className="text-sm" />
              </Link>
            ))}
          </div>
        ) : (
          <Skeleton className="h-7 w-72" />
        )}
        <RecentAlerts limit={4} />
        {latency.data && latency.data.samples > 0 && (
          <p className="border-t pt-3 text-xs text-muted-foreground">
            Alert delivery, last {latency.data.samples}: median {Math.round(latency.data.p50_ms!)} ms, 95th percentile{" "}
            {Math.round(latency.data.p95_ms!)} ms, {Math.round(latency.data.under_1s_share! * 100)}% under 1 s.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/** Live camera numbers (real data, never placeholder figures). Trends arrive with analytics in Phase 4. */
function CameraSummary({ isAdmin }: { isAdmin: boolean }) {
  const cameras = useCameras({ poll: true });
  if (cameras.isPending) return <Skeleton className="h-40" />;
  // An error must not look like "no cameras", so it gets its own state.
  if (cameras.isError) {
    return <ErrorState error={cameras.error} onRetry={() => void cameras.refetch()} title="We couldn't load the cameras" />;
  }
  const list = cameras.data;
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
        <div className="space-y-6 lg:col-span-2">
          <AlertSummary />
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
