import { AlertTriangle, CheckCircle2, ClipboardList, Clock, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useCreateHandover, useHandovers, useReceiveHandover } from "@/hooks/useHandovers";
import { formatDateTime, formatDuration } from "@/lib/format";
import type { Handover } from "@/lib/types";
import { cn } from "@/lib/utils";

export function HandoverPage() {
  const handovers = useHandovers();
  const create = useCreateHandover();
  const [selected, setSelected] = useState<string | null>(null);
  const list = handovers.data ?? [];
  const current = list.find((h) => h.id === selected) ?? list[0];

  const prepare = (shift: "previous" | "current") =>
    create.mutate(shift, {
      onSuccess: (h) => {
        setSelected(h.id);
        toast.success(`Preparing: ${h.shift_label}`);
      },
      onError: (e) => toast.error(e.message),
    });

  return (
    <>
      <PageHeader
        title="Shift handover"
        description="A summary of each shift for the lead taking over: what is still open, and what happened. Written automatically when a shift ends."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => prepare("previous")} disabled={create.isPending}>
              Last shift again
            </Button>
            <Button onClick={() => prepare("current")} disabled={create.isPending}>
              {create.isPending ? <Loader2 className="animate-spin" /> : <ClipboardList />}
              Summarise this shift so far
            </Button>
          </div>
        }
      />
      {handovers.isPending ? (
        <TableSkeleton rows={4} cols={3} />
      ) : handovers.isError ? (
        <ErrorState error={handovers.error} onRetry={() => handovers.refetch()} />
      ) : list.length === 0 || !current ? (
        <EmptyState
          icon={ClipboardList}
          title="No handover summaries yet"
          description="The first one is written a few minutes after the current shift ends. You can also summarise this shift so far."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
          <nav aria-label="Handover summaries" className="space-y-2">
            {list.map((h) => (
              <button
                key={h.id}
                type="button"
                onClick={() => setSelected(h.id)}
                aria-current={h.id === current.id ? "true" : undefined}
                className={cn(
                  "w-full rounded-lg border bg-card p-3 text-left text-sm transition-colors hover:bg-accent focus-visible:outline-2 focus-visible:outline-ring",
                  h.id === current.id && "border-primary ring-1 ring-primary",
                )}
              >
                <div className="font-medium">{h.shift_label}</div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                  <span>{h.source === "schedule" ? "Automatic" : `By ${h.requested_by_name ?? "someone"}`}</span>
                  <StatusLine h={h} />
                </div>
              </button>
            ))}
          </nav>
          <HandoverDetail h={current} />
        </div>
      )}
    </>
  );
}

function StatusLine({ h }: { h: Handover }) {
  if (h.status === "queued" || h.status === "running")
    return (
      <span className="inline-flex items-center gap-1" role="status">
        <Loader2 className="size-3 animate-spin" aria-hidden="true" /> Writing
      </span>
    );
  if (h.status === "failed")
    return (
      <span className="inline-flex items-center gap-1 text-destructive">
        <AlertTriangle className="size-3" aria-hidden="true" /> Failed
      </span>
    );
  if (h.received_at)
    return (
      <span className="inline-flex items-center gap-1">
        <CheckCircle2 className="size-3" aria-hidden="true" /> Received
      </span>
    );
  return (
    <span className="inline-flex items-center gap-1">
      <Clock className="size-3" aria-hidden="true" /> Not yet received
    </span>
  );
}

function Stat({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <div className="rounded-lg border bg-card p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

function HandoverDetail({ h }: { h: Handover }) {
  if (h.status === "queued" || h.status === "running") {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 py-10 text-muted-foreground" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Writing the summary for {h.shift_label}…
        </CardContent>
      </Card>
    );
  }
  if (h.status === "failed" || !h.facts || !h.narrative) {
    return (
      <Card>
        <CardContent className="py-10">
          <p className="flex items-center gap-2 text-destructive">
            <AlertTriangle className="size-4" aria-hidden="true" /> This summary could not be written: {h.error ?? "unknown error"}
          </p>
        </CardContent>
      </Card>
    );
  }
  const f = h.facts;
  const n = h.narrative;
  const v = h.validation;
  const when = h.until < h.shift_end ? "when this summary was written" : "when the shift ended";
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>{h.shift_label}</CardTitle>
          <CardDescription className="flex flex-wrap items-center gap-2">
            <span>Written {formatDateTime(h.finished_at ?? h.created_at)}</span>
            {v && (
              <Badge variant="outline" title={v.mismatches.join(", ") || undefined}>
                {v.mismatches.length === 0 ? <ShieldCheck aria-hidden="true" /> : <AlertTriangle aria-hidden="true" />}
                {v.numbers_checked} numbers checked, {v.mismatches.length} mismatches{v.numbers_bound ? `, ${v.numbers_bound} bound to facts` : ""}
              </Badge>
            )}
            {v && (
              <span className="inline-flex items-center gap-1 text-xs">
                {v.source === "llm" ? (
                  <>
                    <Sparkles className="size-3" aria-hidden="true" /> AI summary{v.model ? ` (${v.model})` : ""}
                  </>
                ) : (
                  "Template summary"
                )}
              </span>
            )}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Open at handover" value={f.open_at_end} />
            <Stat label="Not acknowledged" value={f.unacknowledged_at_end} />
            <Stat label="High or critical open" value={f.severe_open_at_end} />
            <Stat label="Incidents this shift" value={f.incidents} hint={`Previous shift: ${f.previous_shift_incidents}`} />
          </div>
          <p className="leading-relaxed">{n.summary}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Still open</CardTitle>
          <CardDescription>
            {f.open_at_end === 0
              ? `Nothing was open ${when}.`
              : f.open_at_end > f.open_items.length
                ? `The ${f.open_items.length} most severe of ${f.open_at_end}, as they stood ${when}.`
                : `As they stood ${when}.`}
          </CardDescription>
        </CardHeader>
        {f.open_items.length > 0 && (
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Alert</TableHead>
                  <TableHead>Where</TableHead>
                  <TableHead className="hidden sm:table-cell">Waiting</TableHead>
                  <TableHead className="hidden sm:table-cell">State</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {f.open_items.map((i) => (
                  <TableRow key={i.id}>
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-2">
                        <SeverityBadge severity={i.severity} score={i.risk_score ?? undefined} />
                        <Link to={`/incidents/${i.id}`} className="font-medium underline-offset-4 hover:underline">
                          {i.title}
                        </Link>
                      </div>
                      <div className="text-xs text-muted-foreground">Detected {i.detected_label}</div>
                    </TableCell>
                    <TableCell>
                      <div>{i.zone}</div>
                      <div className="text-xs text-muted-foreground">{i.camera}</div>
                    </TableCell>
                    <TableCell className="hidden tabular-nums sm:table-cell">{formatDuration(i.age_s)}</TableCell>
                    <TableCell className="hidden sm:table-cell">{i.acknowledged ? "Acknowledged" : "Not acknowledged"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>For the next shift</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1.5 pl-5 text-sm">
              {n.recommendations.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>During the shift</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1.5 pl-5 text-sm">
              {n.highlights.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>

      <ReceiveCard key={h.id} h={h} />
    </div>
  );
}

function ReceiveCard({ h }: { h: Handover }) {
  const receive = useReceiveHandover();
  const [note, setNote] = useState("");
  const tooLong = note.length > 500;

  if (h.received_at) {
    return (
      <Card>
        <CardContent className="flex items-start gap-2 py-4 text-sm">
          <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            Received by <span className="font-medium">{h.received_by_name ?? "someone"}</span> on {formatDateTime(h.received_at)}
            {h.received_note && <p className="mt-1 text-muted-foreground">“{h.received_note}”</p>}
          </div>
        </CardContent>
      </Card>
    );
  }
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (tooLong) return;
    receive.mutate(
      { id: h.id, note },
      { onSuccess: () => toast.success("Marked as received"), onError: (err) => toast.error(err.message) },
    );
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle>Taking over?</CardTitle>
        <CardDescription>Confirm you have read this. Your name and the time are recorded.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-3" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="handover-note">Note (optional)</Label>
            <Textarea
              id="handover-note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="For example: will check the dock apron first"
              aria-invalid={tooLong}
              aria-describedby="handover-note-hint"
            />
            <p id="handover-note-hint" className={cn("text-xs", tooLong ? "text-destructive" : "text-muted-foreground")}>
              {note.length}/500 characters
            </p>
          </div>
          <Button type="submit" disabled={receive.isPending || tooLong}>
            {receive.isPending ? <Loader2 className="animate-spin" /> : <CheckCircle2 />}
            Mark as received
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
