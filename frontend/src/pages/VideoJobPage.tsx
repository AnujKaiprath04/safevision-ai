import { ArrowLeft, Ban, Film, Loader2, Play, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ChartCard } from "@/components/charts/ChartCard";
import { RiskBreakdown } from "@/components/incidents/RiskBreakdown";
import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { VideoJobStatusBadge } from "@/components/video/VideoJobStatusBadge";
import { VideoTimelineChart } from "@/components/video/VideoTimelineChart";
import { findingSnapshotUrl, useVideoJob, useVideoJobAction, useVideoResults, videoUrl } from "@/hooks/useVideoJobs";
import { formatClock, formatDateTime, violationLabel } from "@/lib/format";
import type { VideoFinding, VideoJob } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

export function VideoJobPage() {
  const { jobId } = useParams();
  const job = useVideoJob(jobId);
  const navigate = useNavigate();
  const action = useVideoJobAction();
  const user = useAuthStore((s) => s.user);
  const [confirm, setConfirm] = useState(false);

  if (job.isPending)
    return (
      <div className="space-y-4" role="status" aria-label="Loading">
        <Skeleton className="h-10 w-1/3" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  if (job.isError) return <ErrorState error={job.error} onRetry={() => job.refetch()} title="We couldn't open this analysis" />;
  const j = job.data;
  const busy = j.status === "queued" || j.status === "running";
  const canDelete = user?.role === "admin" || user?.role === "manager" || j.created_by_name === user?.name;

  const run = (kind: "cancel" | "delete") =>
    action.mutate(
      { id: j.id, action: kind },
      {
        onSuccess: () => {
          if (kind === "delete") {
            toast.success(`Deleted "${j.title}"`);
            navigate("/video");
          } else {
            toast.success("Stopping the analysis");
            void job.refetch();
          }
        },
        onError: (err) => toast.error(err instanceof Error ? err.message : "That didn't work"),
      },
    );

  return (
    <>
      <Button asChild variant="ghost" size="sm" className="mb-2 -ml-2">
        <Link to="/video">
          <ArrowLeft /> All analyses
        </Link>
      </Button>
      <PageHeader
        title={j.title}
        description={`${j.filename} · uploaded ${formatDateTime(j.created_at)}${j.created_by_name ? ` by ${j.created_by_name}` : ""} · required PPE: ${j.required_ppe.join(", ")}`}
        actions={
          <>
            <VideoJobStatusBadge job={j} />
            {busy ? (
              <Button variant="outline" onClick={() => run("cancel")} disabled={action.isPending || j.cancel_requested}>
                <Ban /> Stop
              </Button>
            ) : (
              canDelete && (
                <Button variant="outline" onClick={() => setConfirm(true)}>
                  <Trash2 /> Delete
                </Button>
              )
            )}
          </>
        }
      />
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={`Delete "${j.title}"?`}
        description="The video, its findings and snapshots are removed. This can't be undone."
        confirmLabel="Delete analysis"
        onConfirm={() => run("delete")}
        pending={action.isPending}
      />
      {busy ? (
        <Progress job={j} />
      ) : j.status === "failed" ? (
        <ErrorState error={new Error(j.error ?? "The analysis failed.")} title="The analysis failed" />
      ) : j.status === "cancelled" ? (
        <EmptyState icon={Ban} title="Analysis stopped" description="Delete it and upload the clip again to analyse it from the start." />
      ) : (
        <Results job={j} />
      )}
    </>
  );
}

function Progress({ job }: { job: VideoJob }) {
  return (
    <Card>
      <CardContent className="space-y-3 py-10 text-center">
        <Loader2 className="mx-auto size-8 animate-spin text-muted-foreground" aria-hidden="true" />
        <p className="font-medium">{job.status === "queued" ? "Waiting for the video worker…" : `Analysing: ${job.progress}%`}</p>
        <div
          className="mx-auto h-2 max-w-md overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-label="Analysis progress"
          aria-valuenow={job.progress}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full bg-primary transition-[width] duration-500" style={{ width: `${job.progress}%` }} />
        </div>
        <p className="text-sm text-muted-foreground">
          {job.frames_done ? `${job.frames_done} frames checked, ${job.findings_count} findings so far. ` : ""}
          You can leave this page; the analysis keeps running.
        </p>
      </CardContent>
    </Card>
  );
}

function Results({ job }: { job: VideoJob }) {
  const { findings, timeline } = useVideoResults(job.id, true);
  const player = useRef<HTMLVideoElement>(null);
  const [current, setCurrent] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [videoError, setVideoError] = useState(false);
  const duration = job.duration_s ?? 0;

  const seek = (t: number, play = false) => {
    setCurrent(t);
    const v = player.current;
    if (!v) return;
    v.currentTime = t;
    // play() returns undefined in some environments (older browsers, jsdom), so guard before .catch.
    if (play) void v.play()?.catch(() => undefined);
  };
  const open = (f: VideoFinding) => {
    setSelected(f.id);
    seek(Math.max(0, f.t_start - 1), true);
  };
  const sel = findings.data?.find((f) => f.id === selected) ?? null;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <Card className="overflow-hidden">
          {videoError ? (
            <EmptyState
              className="m-4"
              icon={Film}
              title="This browser can't play the file"
              description="The analysis is complete; only playback is unavailable. Convert the clip to MP4 (H.264) to watch it here."
            />
          ) : (
            <video
              ref={player}
              src={videoUrl(job.id)}
              controls
              preload="metadata"
              className="aspect-video w-full bg-black"
              onTimeUpdate={(e) => setCurrent(e.currentTarget.currentTime)}
              onError={() => setVideoError(true)}
            >
              <track kind="captions" />
            </video>
          )}
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Summary</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <Stat label="Findings" value={String(job.findings_count)} />
              <Stat label="Length" value={duration ? formatClock(duration) : "-"} />
              <Stat label="Frames checked" value={job.frames_done ? `${job.frames_done} (${job.sample_fps}/s)` : "-"} />
              <Stat
                label="Processing"
                value={job.processing_s !== null ? `${job.processing_s} s${job.speed ? ` (${job.speed}× real time)` : ""}` : "-"}
              />
              <Stat label="Model" value={job.model ?? "-"} />
              <Stat
                label="By violation"
                value={Object.entries(job.by_violation).map(([k, v]) => `${v} ${violationLabel(k)}`).join(", ") || "None"}
              />
            </dl>
          </CardContent>
        </Card>
      </div>

      <ChartCard
        title="Timeline"
        description="Bars: violation boxes the detector saw in each time slice. Strip: each finding, from first to last sighting, coloured by severity. Click to jump."
        loading={timeline.isPending || findings.isPending}
        isEmpty={timeline.isError}
        empty={<ErrorState error={timeline.error} onRetry={() => timeline.refetch()} />}
        chart={() =>
          timeline.data && (
            <VideoTimelineChart timeline={timeline.data} findings={findings.data ?? []} duration={duration} current={current} onSeek={(t) => seek(t)} />
          )
        }
        table={() => (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Time</TableHead>
                <TableHead className="text-right">People</TableHead>
                <TableHead>Violation boxes</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {timeline.data?.points
                .filter((p) => p.people || Object.keys(p.violations).length)
                .map((p) => (
                  <TableRow key={p.t}>
                    <TableCell className="tabular-nums">{formatClock(p.t)}</TableCell>
                    <TableCell className="text-right tabular-nums">{p.people}</TableCell>
                    <TableCell>{Object.entries(p.violations).map(([k, v]) => `${v} ${violationLabel(k)}`).join(", ") || "-"}</TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        )}
      />

      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Findings</CardTitle>
            <CardDescription>In order. Select one to jump to it in the video.</CardDescription>
          </CardHeader>
          <CardContent>
            {findings.isPending ? (
              <Skeleton className="h-32 w-full" />
            ) : findings.isError ? (
              <ErrorState error={findings.error} onRetry={() => findings.refetch()} />
            ) : findings.data.length === 0 ? (
              <EmptyState icon={Film} title="No violations found" description={`Nobody was missing ${job.required_ppe.join(" or ")} long enough to raise an alert, and no falls were seen.`} />
            ) : (
              <ul className="space-y-2">
                {findings.data.map((f) => (
                  <li key={f.id}>
                    <button
                      type="button"
                      onClick={() => open(f)}
                      aria-pressed={selected === f.id}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-md border p-2 text-left text-sm hover:bg-muted/60 focus-visible:outline-2 focus-visible:outline-ring",
                        selected === f.id && "border-primary bg-primary/5",
                      )}
                    >
                      <img src={findingSnapshotUrl(f.id)} alt="" className="h-12 w-20 shrink-0 rounded object-cover" loading="lazy" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">{f.title}</span>
                        <span className="block text-xs text-muted-foreground tabular-nums">
                          {formatClock(f.t_start)} to {formatClock(f.t_end)} · {Math.round(f.confidence * 100)}% confidence · seen {f.sightings}×
                        </span>
                      </span>
                      <SeverityBadge severity={f.severity} score={f.risk_score} />
                      <Play className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Why it was flagged</CardTitle>
            <CardDescription>{sel ? `${sel.title} at ${formatClock(sel.t_alert)}` : "Select a finding to see its evidence."}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {sel ? (
              <>
                <img src={findingSnapshotUrl(sel.id)} alt={`Frame where ${sel.title.toLowerCase()} was confirmed`} className="w-full rounded-md border" />
                <ol className="list-decimal space-y-1 pl-5 text-sm">
                  {sel.rule_trace.map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ol>
                <RiskBreakdown factors={sel.risk.factors} score={sel.risk.score} />
              </>
            ) : (
              <p className="text-sm text-muted-foreground">The rule trace and risk breakdown appear here.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="truncate font-medium" title={value}>
        {value}
      </dd>
    </div>
  );
}
