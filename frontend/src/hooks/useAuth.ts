import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { api } from "@/lib/api";
import type { TokenResponse } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<TokenResponse>("/auth/login", { method: "POST", body, noRetry: true }),
    onSuccess: (data) => setSession(data.access_token, data.user),
  });
}

export function useLogout() {
  const clear = useAuthStore((s) => s.clear);
  const qc = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST", noRetry: true }),
    onSettled: () => {
      clear();
      qc.clear(); // drop every cached response from the previous user
      navigate("/login", { replace: true });
    },
  });
}
