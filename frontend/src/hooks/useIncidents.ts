import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type {
  Incident,
  IncidentAction,
  IncidentCounts,
  IncidentRule,
  IncidentSummary,
  LatencyStats,
  Page,
  Severity,
} from "@/lib/types";

export interface IncidentFilters {
  status?: string;
  severity?: Severity;
  camera_id?: string;
  rule?: IncidentRule;
  since?: string;
  until?: string;
  violation?: string;
  zone?: string;
  camera_name?: string;
  page?: number;
  page_size?: number;
  sort?: string;
}

/** Lists refresh when the alert WebSocket says something changed (see useAlertStream). */
export function useIncidents(filters: IncidentFilters) {
  return useQuery({
    queryKey: ["incidents", "list", filters],
    queryFn: () => api<Page<IncidentSummary>>("/incidents", { query: { ...filters } }),
    placeholderData: keepPreviousData,
  });
}

export function useIncident(id: string | undefined) {
  return useQuery({
    queryKey: ["incidents", "detail", id],
    queryFn: () => api<Incident>(`/incidents/${id}`),
    enabled: !!id,
  });
}

export function useIncidentCounts() {
  return useQuery({ queryKey: ["incidents", "summary"], queryFn: () => api<IncidentCounts>("/incidents/summary") });
}

export function useAlertLatency() {
  return useQuery({ queryKey: ["incidents", "latency"], queryFn: () => api<LatencyStats>("/incidents/latency") });
}

export function useIncidentAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { action: IncidentAction; note?: string }) =>
      api<Incident>(`/incidents/${id}/actions`, { method: "POST", body }),
    onSuccess: (data) => {
      qc.setQueryData(["incidents", "detail", id], data);
      qc.invalidateQueries({ queryKey: ["incidents", "list"] });
      qc.invalidateQueries({ queryKey: ["incidents", "summary"] });
    },
  });
}
