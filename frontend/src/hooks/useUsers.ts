import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Page, Role, User } from "@/lib/types";

export interface UserFilters {
  page: number;
  page_size: number;
  q?: string;
  role?: Role;
}

export function useUsers(filters: UserFilters) {
  return useQuery({
    queryKey: ["users", filters],
    queryFn: () => api<Page<User>>("/users", { query: { ...filters, sort: "name" } }),
    placeholderData: keepPreviousData, // keep the old page visible while the next one loads
  });
}

export interface UserInput {
  name: string;
  email: string;
  role: Role;
  password: string;
}

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: UserInput) => api<User>("/users", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useUpdateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; name?: string; role?: Role; is_active?: boolean; password?: string }) =>
      api<User>(`/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}
