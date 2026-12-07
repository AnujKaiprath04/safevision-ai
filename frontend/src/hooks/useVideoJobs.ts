import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, authedMediaUrl } from "@/lib/api";
import type { PpeItem, VideoFinding, VideoJob, VideoTimeline } from "@/lib/types";

const BUSY = new Set(["queued", "running"]);

export function useVideoJobs() {
  return useQuery({
    queryKey: ["video-jobs"],
    queryFn: () => api<VideoJob[]>("/video-jobs"),
    refetchInterval: (q) => (q.state.data?.some((j) => BUSY.has(j.status)) ? 2000 : false),
  });
}

export function useVideoJob(id: string | undefined) {
  return useQuery({
    queryKey: ["video-jobs", id],
    queryFn: () => api<VideoJob>(`/video-jobs/${id}`),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data && BUSY.has(q.state.data.status) ? 1500 : false),
  });
}

export function useVideoResults(id: string | undefined, done: boolean) {
  const findings = useQuery({
    queryKey: ["video-jobs", id, "findings"],
    queryFn: () => api<VideoFinding[]>(`/video-jobs/${id}/findings`),
    enabled: !!id && done,
  });
  const timeline = useQuery({
    queryKey: ["video-jobs", id, "timeline"],
    queryFn: () => api<VideoTimeline>(`/video-jobs/${id}/timeline`),
    enabled: !!id && done,
  });
  return { findings, timeline };
}

export function useUploadVideo() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, title, ppe, fps }: { file: File; title: string; ppe: PpeItem[]; fps: number }) => {
      const form = new FormData();
      form.append("file", file);
      if (title.trim()) form.append("title", title.trim());
      form.append("required_ppe", ppe.join(","));
      form.append("sample_fps", String(fps));
      return api<VideoJob>("/video-jobs", { method: "POST", form });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["video-jobs"] }),
  });
}

export function useVideoJobAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, action }: { id: string; action: "cancel" | "delete" }): Promise<void> => {
      if (action === "cancel") await api<VideoJob>(`/video-jobs/${id}/cancel`, { method: "POST" });
      else await api<void>(`/video-jobs/${id}`, { method: "DELETE" });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["video-jobs"] }),
  });
}

export const videoUrl = (id: string) => authedMediaUrl(`/video-jobs/${id}/video`);
export const findingSnapshotUrl = (id: string) => authedMediaUrl(`/video-findings/${id}/snapshot`);
