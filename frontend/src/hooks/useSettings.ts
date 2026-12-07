import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, authedMediaUrl } from "@/lib/api";
import type { AuditLog, FeedbackStats, ModelFile, NotificationPrefs, Page, RuntimeSettings, RuntimeSettingsValues, User } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

export function useRuntimeSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: () => api<RuntimeSettings>("/settings") });
}

export function useUpdateSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: Partial<RuntimeSettingsValues>) => api<RuntimeSettings>("/settings", { method: "PATCH", body: patch }),
    onSuccess: (data) => {
      qc.setQueryData(["settings"], data);
      void qc.invalidateQueries({ queryKey: ["models"] });
    },
  });
}

export function useFeedbackStats(enabled: boolean) {
  return useQuery({ queryKey: ["feedback-stats"], queryFn: () => api<FeedbackStats>("/feedback"), enabled });
}

export const feedbackExportUrl = () => authedMediaUrl("/feedback/export");

export function useModels(enabled: boolean) {
  return useQuery({ queryKey: ["models"], queryFn: () => api<ModelFile[]>("/models"), enabled });
}

export function useUpdateMe() {
  const setUser = useAuthStore((s) => s.setUser);
  return useMutation({
    mutationFn: (body: { name?: string; notification_prefs?: NotificationPrefs; tour_completed?: boolean }) =>
      api<User>("/auth/me", { method: "PATCH", body }),
    onSuccess: (user) => setUser(user),
  });
}

export interface AuditFilters {
  page: number;
  page_size: number;
  action?: string;
  q?: string;
  since?: string;
}

export function useAuditLogs(filters: AuditFilters) {
  return useQuery({
    queryKey: ["audit", filters],
    queryFn: () => api<Page<AuditLog>>("/audit-logs", { query: { ...filters } }),
    placeholderData: keepPreviousData,
  });
}

export function useAuditActions() {
  return useQuery({ queryKey: ["audit", "actions"], queryFn: () => api<string[]>("/audit-logs/actions") });
}
