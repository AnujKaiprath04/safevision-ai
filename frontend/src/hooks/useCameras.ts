import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Camera, Point, PPEItem, SourceType, Zone, ZoneType } from "@/lib/types";

/** Cameras with live status. Polls every few seconds; WebSocket push replaces this in Phase 3. */
export function useCameras(opts: { poll?: boolean } = {}) {
  return useQuery({
    queryKey: ["cameras"],
    queryFn: () => api<Camera[]>("/cameras"),
    refetchInterval: opts.poll ? 3000 : false,
  });
}

export function useCamera(id: string | undefined, opts: { poll?: boolean } = {}) {
  return useQuery({
    queryKey: ["cameras", id],
    queryFn: () => api<Camera>(`/cameras/${id}`),
    enabled: !!id,
    refetchInterval: opts.poll ? 3000 : false,
  });
}

export interface CameraInput {
  name: string;
  location: string;
  source_type: SourceType;
  source_uri: string;
  fps_target: number;
  enabled?: boolean;
}

export function useSaveCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<CameraInput> & { id?: string }) =>
      id ? api<Camera>(`/cameras/${id}`, { method: "PATCH", body }) : api<Camera>("/cameras", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cameras"] }),
  });
}

export function useDeleteCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/cameras/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cameras"] }),
  });
}

export function useUploadVideo() {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api<{ source_uri: string; filename: string; size_bytes: number }>("/cameras/upload", {
        method: "POST",
        form,
      });
    },
  });
}

export function useZones(cameraId: string | undefined) {
  return useQuery({
    queryKey: ["zones", cameraId],
    queryFn: () => api<Zone[]>(`/cameras/${cameraId}/zones`),
    enabled: !!cameraId,
  });
}

export interface ZoneInput {
  name: string;
  polygon: Point[];
  zone_type: ZoneType;
  criticality: number;
  required_ppe: PPEItem[];
  active?: boolean;
}

export function useSaveZone(cameraId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<ZoneInput> & { id?: string }) =>
      id
        ? api<Zone>(`/zones/${id}`, { method: "PATCH", body })
        : api<Zone>(`/cameras/${cameraId}/zones`, { method: "POST", body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["zones", cameraId] });
      qc.invalidateQueries({ queryKey: ["cameras"] });
    },
  });
}

export function useDeleteZone(cameraId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/zones/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["zones", cameraId] });
      qc.invalidateQueries({ queryKey: ["cameras"] });
    },
  });
}
