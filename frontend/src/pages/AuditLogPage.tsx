import { ChevronDown, ChevronLeft, ChevronRight, ScrollText } from "lucide-react";
import { Fragment, useEffect, useState } from "react";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAuditActions, useAuditLogs } from "@/hooks/useSettings";
import { formatDateTime } from "@/lib/format";
import type { AuditLog } from "@/lib/types";

const PAGE_SIZE = 25;

const RANGES = [
  { value: "all", label: "Any time", days: null },
  { value: "1", label: "Last 24 hours", days: 1 },
  { value: "7", label: "Last 7 days", days: 7 },
  { value: "30", label: "Last 30 days", days: 30 },
] as const;

/** Plain-English names for the actions we know. Unknown ones show their raw code. */
const ACTION_LABELS: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.password_reset": "Reset password",
  "auth.password_change": "Changed password",
  "user.create": "Added a user",
  "user.update": "Changed a user",
  "user.deactivate": "Deactivated a user",
  "camera.create": "Added a camera",
  "camera.update": "Changed a camera",
  "camera.delete": "Removed a camera",
  "zone.create": "Added a zone",
  "zone.update": "Changed a zone",
  "zone.delete": "Removed a zone",
  "incident.acknowledge": "Acknowledged an alert",
  "incident.resolve": "Resolved an alert",
  "incident.false_positive": "Marked an alert as false",
  "incident.reopen": "Reopened an alert",
  "analytics.export": "Exported analytics",
  "settings.update": "Changed settings",
  "video_job.create": "Uploaded a video",
  "video_job.delete": "Deleted a video check",
  "report.create": "Generated a report",
  "document.upload": "Uploaded a document",
  "document.delete": "Deleted a document",
};

function actionLabel(action: string) {
  return ACTION_LABELS[action] ?? action;
}

function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** {from, to} pairs read as "60 → 90"; anything else is shown as JSON. */
function showChange(v: unknown): string {
  if (typeof v === "string") return v;
  if (v && typeof v === "object" && "from" in v && "to" in v) {
    const { from, to } = v as { from: unknown; to: unknown };
    return `${JSON.stringify(from)} → ${JSON.stringify(to)}`;
  }
  return JSON.stringify(v);
}

function sinceFor(range: string): string | undefined {
  const days = RANGES.find((r) => r.value === range)?.days;
  if (!days) return undefined;
  const d = new Date(Date.now() - days * 86_400_000);
  d.setSeconds(0, 0);
  return d.toISOString();
}

function prefixes(actions: string[]) {
  return Array.from(new Set(actions.map((a) => a.split(".")[0]))).sort();
}

export function AuditLogPage() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("all");
  const [range, setRange] = useState<(typeof RANGES)[number]["value"]>("7");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const q = useDebounced(search.trim());
  // Worked out when the range is picked, so the query key stays stable between renders.
  const [since, setSince] = useState(() => sinceFor("7"));

  const actions = useAuditActions();
  const query = useAuditLogs({
    page,
    page_size: PAGE_SIZE,
    action: action === "all" ? undefined : action,
    q: q || undefined,
    since,
  });
  const data = query.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = action !== "all" || !!q || range !== "all";
  const groups = prefixes(actions.data ?? []);

  const reset = () => {
    setAction("all");
    setSearch("");
    setRange("all");
    setSince(undefined);
    setPage(1);
  };

  return (
    <>
      <PageHeader title="Audit log" description="Every change made in SafeVision, who made it and when. Entries can't be edited." />
      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <Input
              type="search"
              placeholder="Search by email or item id"
              aria-label="Search the audit log"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              maxLength={100}
              className="sm:max-w-xs"
            />
            <Select
              value={action}
              onValueChange={(v) => {
                setAction(v);
                setPage(1);
              }}
            >
              <SelectTrigger className="sm:w-56" aria-label="Filter by action">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All actions</SelectItem>
                {groups.map((g) => (
                  <SelectItem key={`g-${g}`} value={g}>
                    All {g.replace("_", " ")} actions
                  </SelectItem>
                ))}
                {(actions.data ?? []).map((a) => (
                  <SelectItem key={a} value={a}>
                    {actionLabel(a)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select
              value={range}
              onValueChange={(v) => {
                setRange(v as typeof range);
                setSince(sinceFor(v));
                setPage(1);
              }}
            >
              <SelectTrigger className="sm:w-44" aria-label="Time range">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {RANGES.map((r) => (
                  <SelectItem key={r.value} value={r.value}>
                    {r.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {query.isLoading ? (
            <TableSkeleton rows={8} cols={4} />
          ) : query.isError ? (
            <ErrorState error={query.error} onRetry={() => void query.refetch()} title="We couldn't load the audit log" />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              icon={ScrollText}
              title={filtered ? "Nothing matches these filters" : "No activity yet"}
              description={filtered ? "Try a wider time range or a different action." : "Sign-ins and changes appear here as they happen."}
              action={
                filtered ? (
                  <Button variant="outline" size="sm" onClick={reset}>
                    Clear filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table aria-busy={query.isFetching}>
                  <TableHeader>
                    <TableRow>
                      <TableHead>When</TableHead>
                      <TableHead>Who</TableHead>
                      <TableHead>What</TableHead>
                      <TableHead>Item</TableHead>
                      <TableHead className="w-24">
                        <span className="sr-only">Details</span>
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.items.map((log) => (
                      <AuditRow key={log.id} log={log} open={open === log.id} onToggle={() => setOpen(open === log.id ? null : log.id)} />
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  {data.total} {data.total === 1 ? "entry" : "entries"}
                </span>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => setPage(page - 1)} disabled={page <= 1}>
                    <ChevronLeft /> Previous
                  </Button>
                  <span>
                    Page {page} of {totalPages}
                  </span>
                  <Button variant="outline" size="sm" onClick={() => setPage(page + 1)} disabled={page >= totalPages}>
                    Next <ChevronRight />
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

function AuditRow({ log, open, onToggle }: { log: AuditLog; open: boolean; onToggle: () => void }) {
  const hasDetails = !!log.changes && Object.keys(log.changes).length > 0;
  const detailsId = `audit-${log.id}`;
  return (
    <Fragment>
      <TableRow>
        <TableCell className="whitespace-nowrap tabular-nums">{formatDateTime(log.ts)}</TableCell>
        <TableCell>{log.actor_email ?? <span className="text-muted-foreground">System</span>}</TableCell>
        <TableCell>
          <div className="flex flex-wrap items-center gap-2">
            <span>{actionLabel(log.action)}</span>
            <Badge variant="muted" className="font-mono">
              {log.action}
            </Badge>
          </div>
        </TableCell>
        <TableCell className="text-muted-foreground">
          {log.entity_type}
          {log.entity_id && <span className="block font-mono text-xs">{log.entity_id}</span>}
        </TableCell>
        <TableCell>
          {hasDetails && (
            <Button variant="ghost" size="sm" onClick={onToggle} aria-expanded={open} aria-controls={detailsId}>
              Details <ChevronDown className={open ? "rotate-180 transition-transform" : "transition-transform"} />
            </Button>
          )}
        </TableCell>
      </TableRow>
      {open && hasDetails && (
        <TableRow>
          <TableCell colSpan={5} className="bg-muted/40">
            <dl id={detailsId} className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
              {Object.entries(log.changes!).map(([k, v]) => (
                <Fragment key={k}>
                  <dt className="font-medium">{k}</dt>
                  <dd className="break-all font-mono text-xs leading-5">{showChange(v)}</dd>
                </Fragment>
              ))}
              {log.ip && (
                <>
                  <dt className="font-medium">IP address</dt>
                  <dd className="font-mono text-xs leading-5">{log.ip}</dd>
                </>
              )}
            </dl>
          </TableCell>
        </TableRow>
      )}
    </Fragment>
  );
}
