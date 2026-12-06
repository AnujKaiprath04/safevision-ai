import { ArrowLeft, Check, Eye, Flame, ListChecks, Loader2, RotateCcw, ScanSearch, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { toast } from "sonner";

import { IncidentImage, type ImageKind } from "@/components/incidents/IncidentImage";
import { IncidentStatusBadge } from "@/components/incidents/IncidentStatusBadge";
import { RiskBreakdown } from "@/components/incidents/RiskBreakdown";
import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { ErrorState } from "@/components/states/ErrorState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useIncident, useIncidentAction } from "@/hooks/useIncidents";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { RULE_LABELS, ZONE_TYPE_LABELS, type Incident, type IncidentAction } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

const HISTORY_LABELS: Record<string, string> = {
  created: "Detected",
  acknowledge: "Acknowledged",
  resolve: "Resolved",
  false_positive: "Marked as false positive",
  reopen: "Reopened",
};

const ACTION_DONE: Record<IncidentAction, string> = {
  acknowledge: "Incident acknowledged",
  resolve: "Incident resolved",
  false_positive: "Marked as false positive. Thanks, this helps retrain the model.",
  reopen: "Incident reopened",
};

function Actions({ incident }: { incident: Incident }) {
  const role = useAuthStore((s) => s.user?.role);
  const act = useIncidentAction(incident.id);
  const [dialog, setDialog] = useState<IncidentAction | null>(null);
  const [note, setNote] = useState("");

  const run = (action: IncidentAction, withNote?: string) =>
    act.mutate(
      { action, note: withNote || undefined },
      {
        onSuccess: () => {
          toast.success(ACTION_DONE[action]);
          setDialog(null);
          setNote("");
        },
        onError: (e) => toast.error(e instanceof ApiError ? e.message : "Could not update the incident"),
      },
    );

  const active = incident.status === "open" || incident.status === "acknowledged";
  const pending = act.isPending ? act.variables?.action : undefined;
  return (
    <div className="flex flex-wrap gap-2">
      {incident.status === "open" && (
        <Button variant="outline" onClick={() => run("acknowledge")} disabled={act.isPending}>
          {pending === "acknowledge" ? <Loader2 className="animate-spin" /> : <Eye />} Acknowledge
        </Button>
      )}
      {active && (
        <>
          <Button onClick={() => setDialog("resolve")} disabled={act.isPending}>
            <Check /> Resolve
          </Button>
          <Button variant="outline" onClick={() => setDialog("false_positive")} disabled={act.isPending}>
            <XCircle /> False positive
          </Button>
        </>
      )}
      {!active && (role === "admin" || role === "manager") && (
        <Button variant="outline" onClick={() => run("reopen")} disabled={act.isPending}>
          {pending === "reopen" ? <Loader2 className="animate-spin" /> : <RotateCcw />} Reopen
        </Button>
      )}
      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{dialog === "resolve" ? "Resolve this incident" : "Mark as false positive"}</DialogTitle>
            <DialogDescription>
              {dialog === "resolve"
                ? "Say what was done, for the record. Optional."
                : "Say what the camera got wrong. The frame is kept to improve the model."}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="incident-note">Note</Label>
            <Textarea
              id="incident-note"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={dialog === "resolve" ? "Worker given a helmet and briefed" : "It was a shadow, not a person"}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>
              Cancel
            </Button>
            <Button onClick={() => dialog && run(dialog, note.trim())} disabled={act.isPending}>
              {act.isPending && <Loader2 className="animate-spin" />}
              {dialog === "resolve" ? "Resolve" : "Mark false positive"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{children}</dd>
    </div>
  );
}

export function IncidentDetailPage() {
  const { incidentId } = useParams();
  const query = useIncident(incidentId);
  const [view, setView] = useState<ImageKind>("snapshot");

  if (query.isPending) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading incident">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-4 lg:grid-cols-3">
          <Skeleton className="aspect-video lg:col-span-2" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }
  if (query.isError) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return (
      <div className="space-y-4">
        <BackLink />
        <ErrorState
          error={query.error}
          title={notFound ? "Incident not found" : "We couldn't load this incident"}
          onRetry={notFound ? undefined : () => query.refetch()}
        />
      </div>
    );
  }
  const i = query.data;
  const xai = i.xai;
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <BackLink />
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-2">
            <h1 className="text-2xl font-semibold tracking-tight">{i.title}</h1>
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <SeverityBadge severity={i.severity} score={i.risk_score} />
              <IncidentStatusBadge status={i.status} />
              <span>
                {i.camera_name}
                {i.zone_name ? ` · ${i.zone_name}` : ""} · {formatDateTime(i.detected_at)}
              </span>
            </div>
          </div>
          <Actions incident={i} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0">
            <div>
              <CardTitle>What the camera saw</CardTitle>
              <CardDescription>
                {view === "snapshot"
                  ? "Red box: what was flagged. Grey box: the person it belongs to."
                  : "Bright areas are where the model looked (EigenCAM)."}
              </CardDescription>
            </div>
            <div role="tablist" aria-label="Image" className="flex shrink-0 gap-1 rounded-lg bg-muted p-1">
              {(["snapshot", "heatmap"] as const).map((k) => (
                <button
                  key={k}
                  role="tab"
                  aria-selected={view === k}
                  onClick={() => setView(k)}
                  className={cn(
                    "rounded-md px-3 py-1 text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring",
                    view === k ? "bg-card shadow-xs" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {k === "snapshot" ? "Snapshot" : "Heatmap"}
                </button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <IncidentImage
              key={view}
              id={i.id}
              kind={view}
              version={view === "heatmap" ? String(i.has_heatmap) : undefined}
              alt={view === "snapshot" ? `Camera frame showing ${i.title.toLowerCase()}` : "Model attention heatmap"}
            />
            {view === "heatmap" && (
              <p className="text-sm text-muted-foreground">
                {xai ? (
                  <>
                    <span className="font-medium text-foreground">{(xai.evidence_share * 100).toFixed(xai.evidence_share < 0.1 ? 1 : 0)}%</span> of the model's
                    attention is inside the flagged box, {xai.attention_lift}× what the box's size alone would get.{" "}
                    {xai.attention_lift < 1.5 && "Low focus: check whether this is a false positive."}
                  </>
                ) : (
                  "The heatmap is computed in the background a moment after the alert."
                )}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Flame className="size-4 text-muted-foreground" aria-hidden="true" /> Risk {i.risk.score}
            </CardTitle>
            <CardDescription>Why it is rated {i.severity}.</CardDescription>
          </CardHeader>
          <CardContent>
            <RiskBreakdown factors={i.risk.factors} score={i.risk.score} />
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ListChecks className="size-4 text-muted-foreground" aria-hidden="true" /> Why this alert fired
            </CardTitle>
            <CardDescription>The checks the rule engine made, in order.</CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="space-y-2">
              {i.rule_trace.map((line, n) => (
                <li key={n} className="flex gap-3 text-sm">
                  <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium tabular-nums">
                    {n + 1}
                  </span>
                  <span>{line}</span>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ScanSearch className="size-4 text-muted-foreground" aria-hidden="true" /> Details
              </CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="divide-y">
                <Fact label="Type">{RULE_LABELS[i.rule]}</Fact>
                <Fact label="Camera">
                  <Link to={`/live/${i.camera_id}`} className="hover:underline">
                    {i.camera_name}
                  </Link>
                </Fact>
                <Fact label="Zone">{i.zone_name ? `${i.zone_name} (${ZONE_TYPE_LABELS[i.zone_type!] ?? i.zone_type})` : "None"}</Fact>
                {i.track_id !== null && <Fact label="Person">#{i.track_id}</Fact>}
                <Fact label="Confidence">{Math.round(i.confidence * 100)}%</Fact>
                <Fact label="First seen">{formatDateTime(i.first_seen)}</Fact>
                <Fact label="Last seen">{formatDateTime(i.last_seen)}</Fact>
                <Fact label="Seen in frames">{i.sightings}</Fact>
                <Fact label="Alert delivered in">{i.delivery ? `${Math.round(i.delivery.latency_ms)} ms` : "Not yet"}</Fact>
                <Fact label="Model">{i.model_version}</Fact>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>History</CardTitle>
            </CardHeader>
            <CardContent>
              <ol className="space-y-3">
                {i.history.map((h, n) => (
                  <li key={n} className="text-sm">
                    <div className="font-medium">
                      {HISTORY_LABELS[h.action] ?? h.action}
                      {h.by_name && <span className="font-normal text-muted-foreground"> by {h.by_name}</span>}
                    </div>
                    <div className="text-xs text-muted-foreground">{formatDateTime(h.at)}</div>
                    {h.note && <p className="mt-1 rounded-md bg-muted px-2 py-1">{h.note}</p>}
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function BackLink() {
  return (
    <Link to="/incidents" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="size-4" aria-hidden="true" /> All alerts
    </Link>
  );
}
