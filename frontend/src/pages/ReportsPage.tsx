import { AlertTriangle, FileText, Loader2, ShieldCheck, ExternalLink, Sparkles } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { reportPdfUrl, useCreateReport, useReports } from "@/hooks/useReports";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { localToday, viewerTimeZone } from "@/lib/range";
import type { Report, ReportKind } from "@/lib/types";

export function ReportsPage() {
  const reports = useReports();
  return (
    <>
      <PageHeader title="Reports" description="Daily and weekly safety reports as PDFs. Every number in the summary is checked against the data." />
      <div className="grid gap-4 lg:grid-cols-[20rem_1fr]">
        <GenerateCard />
        <Card>
          <CardHeader>
            <CardTitle>Generated reports</CardTitle>
            <CardDescription>Newest first. Reports take a few seconds; this list updates by itself.</CardDescription>
          </CardHeader>
          <CardContent>
            {reports.isPending ? (
              <TableSkeleton rows={4} cols={4} />
            ) : reports.isError ? (
              <ErrorState error={reports.error} onRetry={() => reports.refetch()} />
            ) : reports.data.length === 0 ? (
              <EmptyState icon={FileText} title="No reports yet" description="Pick a period on the left and generate your first report." />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Report</TableHead>
                    <TableHead className="hidden md:table-cell">Summary check</TableHead>
                    <TableHead className="text-right">PDF</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {reports.data.map((r) => (
                    <ReportRow key={r.id} r={r} />
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function GenerateCard() {
  const create = useCreateReport();
  const today = localToday();
  const [kind, setKind] = useState<ReportKind>("weekly");
  const [day, setDay] = useState(today);
  const [error, setError] = useState<string | null>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return setError("Pick a date.");
    if (day > today) return setError("Pick today or an earlier date.");
    create.mutate(
      { kind, day, tz: viewerTimeZone() },
      {
        onSuccess: (r) => toast.success(`Generating: ${r.title}, ${r.period_label}`),
        onError: (err) => setError(err instanceof ApiError ? (err.fieldErrors.day ?? err.message) : "Couldn't start the report."),
      },
    );
  };

  return (
    <Card className="h-fit">
      <CardHeader>
        <CardTitle>New report</CardTitle>
        <CardDescription>Times use your time zone ({viewerTimeZone()}).</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="report-kind">Period</Label>
            <Select value={kind} onValueChange={(v) => setKind(v as ReportKind)}>
              <SelectTrigger id="report-kind">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="weekly">Weekly (Monday to Sunday)</SelectItem>
                <SelectItem value="daily">Daily</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-day">{kind === "weekly" ? "Any day in the week" : "Day"}</Label>
            <Input
              id="report-day"
              type="date"
              value={day}
              max={today}
              onChange={(e) => setDay(e.target.value)}
              aria-invalid={!!error}
              aria-describedby={error ? "report-error" : undefined}
            />
          </div>
          {error && (
            <p id="report-error" role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={create.isPending}>
            {create.isPending ? <Loader2 className="animate-spin" /> : <FileText />}
            Generate PDF
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

/** Neutral badges with an icon and words: red, amber and green are kept for incident severity. */
export function ValidatorBadge({ r }: { r: Report }) {
  if (r.status !== "ready" || r.mismatches === null) return <span className="text-sm text-muted-foreground">-</span>;
  const checked = r.validation?.numbers_checked ?? 0;
  const source =
    r.narrative_source === "llm" ? (
      <span className="inline-flex items-center gap-1">
        <Sparkles className="size-3" aria-hidden="true" /> AI summary{r.validation?.model ? ` (${r.validation.model})` : ""}
      </span>
    ) : (
      "Template summary"
    );
  return (
    <div className="space-y-1">
      {r.mismatches === 0 ? (
        <Badge variant="outline">
          <ShieldCheck aria-hidden="true" /> {checked} numbers checked, 0 mismatches
        </Badge>
      ) : (
        <Badge variant="outline" title={r.validation?.mismatches.join(", ")}>
          <AlertTriangle aria-hidden="true" /> {r.mismatches} {r.mismatches === 1 ? "mismatch" : "mismatches"}
        </Badge>
      )}
      <div className="text-xs text-muted-foreground">{source}</div>
    </div>
  );
}

function ReportRow({ r }: { r: Report }) {
  return (
    <TableRow>
      <TableCell>
        <div className="font-medium">{r.title}</div>
        <div className="text-sm text-muted-foreground">{r.period_label}</div>
        <div className="text-xs text-muted-foreground">
          Requested {formatDateTime(r.created_at)}
          {r.requested_by_name ? ` by ${r.requested_by_name}` : ""}
        </div>
        {r.status === "failed" && (
          <p className="mt-1 flex items-center gap-1 text-xs text-destructive">
            <AlertTriangle className="size-3" aria-hidden="true" /> Failed: {r.error ?? "unknown error"}
          </p>
        )}
        <div className="mt-1 md:hidden">
          <ValidatorBadge r={r} />
        </div>
      </TableCell>
      <TableCell className="hidden md:table-cell">
        <ValidatorBadge r={r} />
      </TableCell>
      <TableCell className="text-right">
        {r.status === "ready" && r.has_pdf ? (
          <Button asChild variant="outline" size="sm">
            <a href={reportPdfUrl(r.id)} target="_blank" rel="noopener noreferrer">
              <ExternalLink /> Open PDF
            </a>
          </Button>
        ) : r.status === "failed" ? (
          <span className="text-sm text-muted-foreground">No PDF</span>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground" role="status">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" /> {r.status === "queued" ? "Waiting" : "Generating"}
          </span>
        )}
      </TableCell>
    </TableRow>
  );
}
