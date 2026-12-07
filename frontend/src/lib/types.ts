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
