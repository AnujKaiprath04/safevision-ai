import { BarChart3, Download, FlaskConical, Grid3x3, Loader2, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";

import { KpiTiles } from "@/components/analytics/KpiTiles";
import { ChartCard } from "@/components/charts/ChartCard";
import { ComplianceTrendChart } from "@/components/charts/ComplianceTrendChart";
import { STACK_ORDER, hourLabel } from "@/components/charts/scales";
import { SeverityLegend, SeverityTrendChart } from "@/components/charts/SeverityTrendChart";
import { ViolationBars } from "@/components/charts/ViolationBars";
import { HeatmapLegend, ZoneHourHeatmap } from "@/components/charts/ZoneHourHeatmap";
import { formatBucket } from "@/components/charts/chart-utils";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  type AnalyticsParams,
  exportIncidentsCsv,
  useCameraComparison,
  useKpis,
  useTrends,
  useViolationTypes,
  useZoneHeatmap,
} from "@/hooks/useAnalytics";
import { useCameras } from "@/hooks/useCameras";
import { ApiError } from "@/lib/api";
import { formatDuration, formatInt, formatPct } from "@/lib/format";
import { isRangePreset, previousLabel, RANGE_PRESETS, rangeFor, type RangePreset, viewerTimeZone } from "@/lib/range";
import { SEVERITY_LABELS } from "@/lib/types";

export function AnalyticsPage() {
  // Filters live in the URL so a view can be bookmarked or shared.
  const [search, setSearch] = useSearchParams();
  const rawRange = search.get("range");
  const preset: RangePreset = isRangePreset(rawRange) ? rawRange : "7d";
  const camera = search.get("camera") ?? "all";
  const cameras = useCameras();
  const [exporting, setExporting] = useState(false);

  const params: AnalyticsParams = useMemo(
    () => ({ ...rangeFor(preset), tz: viewerTimeZone(), camera_id: camera === "all" ? undefined : camera }),
    [preset, camera],
  );
  const kpis = useKpis(params);
  const trends = useTrends(params);
  const heat = useZoneHeatmap(params);
  const violations = useViolationTypes(params);
  const cams = useCameraComparison(params);
  const prevLabel = previousLabel(preset);

  const set = (key: string, value: string, fallback: string) => {
    const next = new URLSearchParams(search);
    if (value === fallback) next.delete(key);
    else next.set(key, value);
    setSearch(next, { replace: true });
  };

  const onExport = async () => {
    setExporting(true);
    try {
      const name = await exportIncidentsCsv(params);
      toast.success(`Downloaded ${name}`);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Export failed. Try again.");
    } finally {
      setExporting(false);
    }
  };

  const points = trends.data?.points ?? [];
  const unit = trends.data?.unit ?? "day";
  const rangeLabel = RANGE_PRESETS.find((p) => p.value === preset)!.label.toLowerCase();

  return (
    <>
      <PageHeader
        title="Analytics"
        description="Compliance, incident trends and response times across your cameras."
        actions={
          <Button variant="outline" onClick={onExport} disabled={exporting || kpis.isLoading}>
            {exporting ? <Loader2 className="animate-spin" /> : <Download />} Export CSV
          </Button>
        }
      />

      <div className="mb-6 flex flex-wrap items-end gap-3" role="group" aria-label="Filters">
        <div className="space-y-1">
          <Label htmlFor="range">Date range</Label>
          <Select value={preset} onValueChange={(v) => set("range", v, "7d")}>
            <SelectTrigger id="range" className="w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {RANGE_PRESETS.map((p) => (
                <SelectItem key={p.value} value={p.value}>
                  {p.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="camera">Camera</Label>
          <Select value={camera} onValueChange={(v) => set("camera", v, "all")}>
            <SelectTrigger id="camera" className="w-60">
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
        <p className="pb-2 text-xs text-muted-foreground">Times in {params.tz}</p>
      </div>

      {kpis.isError ? (
        <ErrorState error={kpis.error} onRetry={() => kpis.refetch()} />
      ) : (
        <div className="space-y-6">
          {kpis.data && kpis.data.demo_incidents > 0 && (
            <Alert>
              <FlaskConical aria-hidden="true" />
              <AlertTitle>This range includes demo data</AlertTitle>
              <AlertDescription>
                {formatInt(kpis.data.demo_incidents)} of {formatInt(kpis.data.incidents)} incidents were generated by the demo
                seed script, not seen by a camera. They are marked “demo” in the CSV export.
              </AlertDescription>
            </Alert>
          )}

          <div className={kpis.isPlaceholderData ? "opacity-60 transition-opacity" : undefined}>
            <KpiTiles k={kpis.data} loading={kpis.isLoading} prevLabel={prevLabel} />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <ChartCard
              title={`Incidents per ${unit}`}
              description={`By severity, ${rangeLabel}`}
              legend={<SeverityLegend />}
              loading={trends.isLoading}
              stale={trends.isPlaceholderData}
              isEmpty={!points.some((p) => p.total > 0)}
              empty={<EmptyState icon={ShieldCheck} title="No incidents in this range" description="Nothing was flagged. Try a longer range." />}
              chart={() => <SeverityTrendChart points={points} unit={unit} />}
              table={() => (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{unit === "day" ? "Day" : "Hour"}</TableHead>
                      {STACK_ORDER.map((s) => (
                        <TableHead key={s} className="text-right">
                          {SEVERITY_LABELS[s]}
                        </TableHead>
                      ))}
                      <TableHead className="text-right">Total</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {points.map((p) => (
                      <TableRow key={p.start}>
                        <TableCell>{formatBucket(p.start, unit, "long")}</TableCell>
                        {STACK_ORDER.map((s) => (
                          <TableCell key={s} className="text-right tabular-nums">
                            {p[s]}
                          </TableCell>
                        ))}
                        <TableCell className="text-right font-medium tabular-nums">{p.total}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            />
            <ChartCard
              title={`PPE compliance per ${unit}`}
              description="Share of person-frames in PPE zones with all required gear"
              loading={trends.isLoading}
              stale={trends.isPlaceholderData}
              isEmpty={!points.some((p) => p.compliance !== null)}
              empty={
                <EmptyState
                  icon={ShieldCheck}
                  title="No compliance data yet"
                  description="Compliance is measured when people are seen inside a zone that requires PPE."
                />
              }
              chart={() => <ComplianceTrendChart points={points} unit={unit} />}
              table={() => (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{unit === "day" ? "Day" : "Hour"}</TableHead>
                      <TableHead className="text-right">Compliance</TableHead>
                      <TableHead className="text-right">Person-frames</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {points.map((p) => (
                      <TableRow key={p.start}>
                        <TableCell>{formatBucket(p.start, unit, "long")}</TableCell>
                        <TableCell className="text-right tabular-nums">{formatPct(p.compliance)}</TableCell>
                        <TableCell className="text-right tabular-nums">{formatInt(p.person_frames)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            />
          </div>

          <ChartCard
            title="When and where incidents happen"
            description={`Incidents per zone and hour of day (${params.tz}), ${rangeLabel}. Stronger colour means more.`}
            legend={heat.data && <HeatmapLegend max={heat.data.max} />}
            loading={heat.isLoading}
            stale={heat.isPlaceholderData}
            isEmpty={!heat.data?.rows.length}
            empty={<EmptyState icon={Grid3x3} title="No incidents in this range" description="The heatmap fills in as alerts come in." />}
            chart={() => <ZoneHourHeatmap rows={heat.data!.rows} max={heat.data!.max} />}
            table={() => (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Zone</TableHead>
                    <TableHead>Camera</TableHead>
                    <TableHead className="text-right">Total</TableHead>
                    <TableHead>Busiest hour</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {heat.data!.rows.map((r) => {
                    const peak = r.hours.indexOf(Math.max(...r.hours));
                    return (
                      <TableRow key={r.zone_id ?? "none"}>
                        <TableCell className="font-medium">{r.zone_name}</TableCell>
                        <TableCell>{r.camera_name}</TableCell>
                        <TableCell className="text-right tabular-nums">{r.total}</TableCell>
                        <TableCell className="tabular-nums">
                          {hourLabel(peak)} to {hourLabel((peak + 1) % 24)} ({r.hours[peak]})
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            )}
          />

          <ChartCard
            title="By violation type"
            description={`Incidents ${rangeLabel}`}
            loading={violations.isLoading}
            stale={violations.isPlaceholderData}
            isEmpty={!violations.data?.length}
            empty={<EmptyState icon={BarChart3} title="No incidents in this range" />}
            chart={() => <ViolationBars rows={violations.data!} />}
            table={() => (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Violation</TableHead>
                    <TableHead className="text-right">Incidents</TableHead>
                    <TableHead className="text-right">Avg risk</TableHead>
                    <TableHead className="text-right">False positives</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {violations.data!.map((v) => (
                    <TableRow key={v.violation}>
                      <TableCell>{v.label}</TableCell>
                      <TableCell className="text-right tabular-nums">{v.incidents}</TableCell>
                      <TableCell className="text-right tabular-nums">{v.avg_risk}</TableCell>
                      <TableCell className="text-right tabular-nums">{formatPct(v.false_positive_rate, 0)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          />
          <CameraComparison rows={cams.data} loading={cams.isLoading} stale={cams.isPlaceholderData} />
        </div>
      )}
    </>
  );
}

function CameraComparison({
  rows,
  loading,
  stale,
  className,
}: {
  rows?: ReturnType<typeof useCameraComparison>["data"];
  loading: boolean;
  stale: boolean;
  className?: string;
}) {
  const max = Math.max(1, ...(rows ?? []).map((r) => r.incidents));
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle className="text-base">Camera comparison</CardTitle>
        <CardDescription>Incidents, compliance and response times per camera</CardDescription>
      </CardHeader>
      <CardContent className={stale ? "opacity-60 transition-opacity" : undefined}>
        {loading ? (
          <Skeleton className="h-40 w-full" />
        ) : !rows?.length ? (
          <EmptyState icon={BarChart3} title="No cameras yet" description="Add a camera to compare sites." />
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Camera</TableHead>
                  <TableHead className="w-40">Incidents</TableHead>
                  <TableHead className="text-right">High or critical</TableHead>
                  <TableHead className="text-right">Compliance</TableHead>
                  <TableHead className="text-right">To acknowledge</TableHead>
                  <TableHead className="text-right">To resolve</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.camera_id}>
                    <TableCell>
                      <span className="block font-medium">{r.camera_name}</span>
                      {r.location && <span className="block text-xs text-muted-foreground">{r.location}</span>}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <span className="w-10 text-right tabular-nums">{r.incidents}</span>
                        <span className="h-2 flex-1 rounded-r-full bg-muted" aria-hidden="true">
                          <span
                            className="block h-2 rounded-r-full bg-primary"
                            style={{ width: `${(r.incidents / max) * 100}%` }}
                          />
                        </span>
                      </div>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{r.severe}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatPct(r.compliance)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatDuration(r.mtta_s)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatDuration(r.mttr_s)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
