import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Handover } from "@/lib/types";

const BUSY = new Set(["queued", "running"]);

export function useHandovers() {
  return useQuery({
    queryKey: ["handovers"],
    queryFn: () => api<Handover[]>("/handovers"),
    // Poll while a summary is being written; otherwise check for the scheduled one every minute.
    refetchInterval: (q) => (q.state.data?.some((h) => BUSY.has(h.status)) ? 2000 : 60_000),
  });
}

export function useCreateHandover() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (shift: "previous" | "current") => api<Handover>("/handovers", { method: "POST", body: { shift } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["handovers"] }),
  });
}

export function useReceiveHandover() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, note }: { id: string; note: string }) =>
      api<Handover>(`/handovers/${id}/receive`, { method: "POST", body: { note: note.trim() || null } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["handovers"] }),
  });
}
