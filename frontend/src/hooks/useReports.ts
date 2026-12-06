import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, authedMediaUrl } from "@/lib/api";
import type { Report, ReportKind } from "@/lib/types";

const BUSY = new Set(["queued", "running"]);

export function useReports() {
  return useQuery({
    queryKey: ["reports"],
    queryFn: () => api<Report[]>("/reports"),
    // Poll while a report is being generated.
    refetchInterval: (q) => (q.state.data?.some((r) => BUSY.has(r.status)) ? 2000 : false),
  });
}

export function useCreateReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: ReportKind; day: string; tz: string }) => api<Report>("/reports", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }),
  });
}

export const reportPdfUrl = (id: string) => authedMediaUrl(`/reports/${id}/pdf`);
