// Types that mirror the backend Pydantic models (app/models/*.py).

export type Role = "admin" | "manager" | "officer";

export interface NotificationPrefs {
  sound: boolean;
  email: boolean;
  min_severity: "low" | "medium" | "high" | "critical";
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  is_active: boolean;
  notification_prefs: NotificationPrefs;
  tour_completed: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: User;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Admin",
  manager: "Site Manager",
  officer: "Safety Officer",
};

// ---- Cameras & zones (Phase 2) -------------------------------------------

export type SourceType = "rtsp" | "http" | "file" | "device";
export type CameraState = "starting" | "online" | "reconnecting" | "offline" | "disabled" | "error";

export interface CameraStatus {
  state: CameraState;
  fps: number;
  last_frame_at: string | null;
  message: string | null;
  model: string | null;
  people: number;
}

export interface Camera {
  id: string;
  name: string;
  location: string;
  source_type: SourceType;
  source_display: string;
  fps_target: number;
  enabled: boolean;
  is_demo: boolean;
  zone_count: number;
  status: CameraStatus;
  created_at: string;
  updated_at: string;
}

export type ZoneType = "restricted" | "ppe_required";
export type PPEItem = "helmet" | "vest" | "gloves" | "boots" | "goggles";
export type Point = [number, number];

export interface Zone {
  id: string;
  camera_id: string;
  name: string;
  polygon: Point[];
  zone_type: ZoneType;
  criticality: number;
  required_ppe: PPEItem[];
  active: boolean;
  created_at: string;
  updated_at: string;
}

export const SOURCE_LABELS: Record<SourceType, string> = {
  rtsp: "IP camera (RTSP)",
  http: "Phone or web stream (HTTP)",
  file: "Video file",
  device: "Webcam on the server",
};

export const ZONE_TYPE_LABELS: Record<ZoneType, string> = {
  ppe_required: "Safety gear required",
  restricted: "No entry",
};

export const PPE_LABELS: Record<PPEItem, string> = {
  helmet: "Helmet",
  vest: "Hi-vis vest",
  gloves: "Gloves",
  boots: "Safety boots",
  goggles: "Goggles",
};

export const CRITICALITY_LABELS: Record<number, string> = {
  1: "1 · Low",
  2: "2 · Moderate",
  3: "3 · Significant",
  4: "4 · High",
  5: "5 · Critical",
};
