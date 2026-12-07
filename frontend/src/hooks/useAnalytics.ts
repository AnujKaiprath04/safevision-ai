import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, downloadFile } from "@/lib/api";
import type { CameraStats, Kpis, Trends, ViolationStats, ZoneHourHeatmap } from "@/lib/types";

export interface AnalyticsParams {
  from: string;
  to: string;
  tz: string;
  camera_id?: string;
}

function useAnalytics<T>(name: string, params: AnalyticsParams) {
  return useQuery({
    queryKey: ["analytics", name, params],
    queryFn: () => api<T>(`/analytics/${name}`, { query: { ...params } }),
    // Refetch keeps the frame: charts hold the previous range (dimmed) while the new one loads.
    placeholderData: keepPreviousData,
  });
}

export const useKpis = (p: AnalyticsParams) => useAnalytics<Kpis>("kpis", p);
export const useTrends = (p: AnalyticsParams) => useAnalytics<Trends>("trends", p);
export const useZoneHeatmap = (p: AnalyticsParams) => useAnalytics<ZoneHourHeatmap>("heatmap", p);

export function useCameraComparison(p: AnalyticsParams) {
  const q = useAnalytics<{ cameras: CameraStats[] }>("cameras", p);
  return { ...q, data: q.data?.cameras };
}

export function useViolationTypes(p: AnalyticsParams) {
  const q = useAnalytics<{ violations: ViolationStats[] }>("violation-types", p);
  return { ...q, data: q.data?.violations };
}

export function exportIncidentsCsv(p: AnalyticsParams): Promise<string> {
  return downloadFile("/analytics/export.csv", { query: { ...p } }, "safevision-incidents.csv");
}
