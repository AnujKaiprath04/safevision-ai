import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { ChatReply, ChatSession, ChatSessionSummary, CopilotStatus, KnowledgeDocument } from "@/lib/types";

const BUSY = new Set(["queued", "indexing"]);

export function useCopilotStatus() {
  return useQuery({ queryKey: ["copilot", "status"], queryFn: () => api<CopilotStatus>("/copilot/status") });
}

export function useDocuments() {
  return useQuery({
    queryKey: ["documents"],
    queryFn: () => api<KnowledgeDocument[]>("/documents"),
    // Poll while something is still being indexed.
    refetchInterval: (q) => (q.state.data?.some((d) => BUSY.has(d.status)) ? 2000 : false),
  });
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, title }: { file: File; title?: string }) => {
      const form = new FormData();
      form.append("file", file);
      if (title?.trim()) form.append("title", title.trim());
      return api<KnowledgeDocument>("/documents", { method: "POST", form });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["documents"] });
      void qc.invalidateQueries({ queryKey: ["copilot", "status"] });
    },
  });
}

export function useDocumentAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, action }: { id: string; action: "delete" | "reindex" }): Promise<void> => {
      if (action === "delete") await api<void>(`/documents/${id}`, { method: "DELETE" });
      else await api<KnowledgeDocument>(`/documents/${id}/reindex`, { method: "POST" });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["documents"] });
      void qc.invalidateQueries({ queryKey: ["copilot", "status"] });
    },
  });
}

export function useChatSessions() {
  return useQuery({ queryKey: ["copilot", "sessions"], queryFn: () => api<ChatSessionSummary[]>("/copilot/sessions") });
}

export function useChatSession(id: string | null) {
  return useQuery({
    queryKey: ["copilot", "session", id],
    queryFn: () => api<ChatSession>(`/copilot/sessions/${id}`),
    enabled: !!id,
  });
}

export function useAskCopilot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { message: string; session_id?: string; tz: string }) =>
      api<ChatReply>("/copilot/chat", { method: "POST", body }),
    onSuccess: (reply) => {
      void qc.invalidateQueries({ queryKey: ["copilot", "sessions"] });
      void qc.invalidateQueries({ queryKey: ["copilot", "session", reply.session_id] });
    },
  });
}

export function useDeleteChat() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/copilot/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["copilot", "sessions"] }),
  });
}
