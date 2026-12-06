import { Bell, ChevronLeft, ChevronRight, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { IncidentStatusBadge } from "@/components/incidents/IncidentStatusBadge";
import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useCameras } from "@/hooks/useCameras";
import { useIncidents } from "@/hooks/useIncidents";
import { formatDateTime } from "@/lib/format";
import { timeAgo } from "@/lib/time";
import { RULE_LABELS, SEVERITY_LABELS, type IncidentRule, type Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 15;
const LINKED_FILTERS = ["since", "until", "violation", "zone", "camera_name"] as const;

function linkedSummary(p: URLSearchParams): string {
  const parts: string[] = [];
  const v = p.get("violation");
  if (v) parts.push(v.replace(/^no_/, "no ").replace(/_/g, " "));
  if (p.get("zone")) parts.push(`zone ${p.get("zone")}`);
  if (p.get("camera_name")) parts.push(`camera ${p.get("camera_name")}`);
  const since = p.get("since");
  const until = p.get("until");
  if (since || until) parts.push(`${since ? formatDateTime(since) : "the start"} to ${until ? formatDateTime(until) : "now"}`);
  return parts.join(" · ");
}
const TABS = [
  { value: "active", label: "Needs attention" },
  { value: "resolved", label: "Resolved" },
  { value: "false_positive", label: "False positives" },
  { value: "all", label: "All" },
] as const;

export function IncidentsPage() {
  // Filters live in the URL, so a filtered list can be shared or bookmarked.
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "active";
  const severity = (params.get("severity") ?? "all") as Severity | "all";
  const camera = params.get("camera") ?? "all";
  const rule = (params.get("rule") ?? "all") as IncidentRule | "all";
  const [page, setPage] = useState(1);
  const cameras = useCameras();
  // Extra filters arrive from a Copilot source link ("the incidents behind this count").
  const linked = Object.fromEntries(LINKED_FILTERS.map((k) => [k, params.get(k) ?? undefined]));
  const hasLinked = LINKED_FILTERS.some((k) => params.get(k));
  const clearLinked = () => {
    const next = new URLSearchParams(params);
    LINKED_FILTERS.forEach((k) => next.delete(k));
    setParams(next, { replace: true });
    setPage(1);
  };

  const set = (key: string, value: string, fallback: string) => {
    const next = new URLSearchParams(params);
    if (value === fallback) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
    setPage(1);
  };

  const query = useIncidents({
    status: status === "all" ? undefined : status,
    severity: severity === "all" ? undefined : severity,
    camera_id: camera === "all" ? undefined : camera,
    rule: rule === "all" ? undefined : rule,
    ...linked,
    page,
    page_size: PAGE_SIZE,
  });
  const data = query.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = severity !== "all" || camera !== "all" || rule !== "all" || hasLinked;

  return (
    <>
      <PageHeader title="Alerts" description="Safety incidents detected on your cameras. New ones appear here the moment they happen." />
      <Card>
        <CardContent className="space-y-4 pt-6">
          <div role="tablist" aria-label="Incident status" className="flex flex-wrap gap-1 rounded-lg bg-muted p-1 sm:w-fit">
            {TABS.map((t) => (
              <button
                key={t.value}
                role="tab"
                aria-selected={status === t.value}
                onClick={() => set("status", t.value, "active")}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-ring",
                  status === t.value ? "bg-card shadow-xs" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
          {hasLinked && (
            <div className="flex flex-col gap-2 rounded-lg border bg-muted/40 px-3 py-2 text-sm sm:flex-row sm:items-center sm:justify-between">
              <span>
                <span className="font-medium">Filtered by a Copilot answer:</span> {linkedSummary(params)}
              </span>
              <Button variant="ghost" size="sm" onClick={clearLinked}>
                <X /> Clear
              </Button>
            </div>
          )}
          <div className="flex flex-col gap-3 sm:flex-row">
            <Select value={severity} onValueChange={(v) => set("severity", v, "all")}>
              <SelectTrigger className="sm:w-44" aria-label="Filter by severity">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All severities</SelectItem>
                {(["critical", "high", "medium", "low"] as Severity[]).map((s) => (
                  <SelectItem key={s} value={s}>
                    {SEVERITY_LABELS[s]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={rule} onValueChange={(v) => set("rule", v, "all")}>
              <SelectTrigger className="sm:w-52" aria-label="Filter by type">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All types</SelectItem>
                {(Object.keys(RULE_LABELS) as IncidentRule[]).map((r) => (
                  <SelectItem key={r} value={r}>
                    {RULE_LABELS[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={camera} onValueChange={(v) => set("camera", v, "all")}>
              <SelectTrigger className="sm:w-52" aria-label="Filter by camera">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All cameras</SelectItem>
                {cameras.data?.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {query.isPending ? (
            <TableSkeleton cols={5} />
          ) : query.isError ? (
            <ErrorState error={query.error} onRetry={() => query.refetch()} />
          ) : data && data.items.length === 0 ? (
            status === "active" && !filtered ? (
              <EmptyState
                icon={ShieldCheck}
                title="Nothing needs attention"
                description="No open alerts. When a camera sees missing safety gear, someone in a restricted zone or a fall, it will show up here and pop up on screen."
              />
            ) : (
              <EmptyState icon={Bell} title="No alerts match" description="Try another status tab or clear the filters." />
            )
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Alert</TableHead>
                    <TableHead>Severity</TableHead>
                    <TableHead className="hidden md:table-cell">Where</TableHead>
                    <TableHead className="hidden sm:table-cell">When</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data!.items.map((i) => (
                    <TableRow key={i.id} className="relative">
                      <TableCell>
                        <Link
                          to={`/incidents/${i.id}`}
                          className="font-medium after:absolute after:inset-0 hover:underline focus-visible:outline-2 focus-visible:outline-ring"
                        >
                          {i.title}
                        </Link>
                        <div className="text-xs text-muted-foreground">{RULE_LABELS[i.rule]}</div>
                      </TableCell>
                      <TableCell>
                        <SeverityBadge severity={i.severity} score={i.risk_score} />
                      </TableCell>
                      <TableCell className="hidden md:table-cell">
                        <div>{i.camera_name ?? "Unknown camera"}</div>
                        <div className="text-xs text-muted-foreground">{i.zone_name ?? "No zone"}</div>
                      </TableCell>
                      <TableCell className="hidden text-muted-foreground sm:table-cell" title={formatDateTime(i.detected_at)}>
                        {timeAgo(i.detected_at)}
                      </TableCell>
                      <TableCell>
                        <IncidentStatusBadge status={i.status} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  {data!.total} alert{data!.total === 1 ? "" : "s"}
                </span>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    <ChevronLeft />
                  </Button>
                  <span>
                    Page {page} of {totalPages}
                  </span>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label="Next page"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    <ChevronRight />
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
