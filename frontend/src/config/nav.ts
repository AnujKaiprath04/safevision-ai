import {
  BarChart3,
  Bell,
  Bot,
  Camera,
  ClipboardList,
  FileText,
  Film,
  LayoutDashboard,
  type LucideIcon,
  MonitorPlay,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";

import type { Role } from "@/lib/types";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  roles: Role[];
  /** The build phase that delivers the page. Items from later phases render disabled. */
  phase: number;
  description: string;
}

const ALL: Role[] = ["admin", "manager", "officer"];

/** Current build phase. Bump this as each phase is merged. */
export const CURRENT_PHASE = 9;

export const NAV_SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: "Monitor",
    items: [
      { label: "Dashboard", to: "/dashboard", icon: LayoutDashboard, roles: ALL, phase: 1, description: "Today at a glance" },
      { label: "Live monitoring", to: "/live", icon: MonitorPlay, roles: ALL, phase: 2, description: "Watch camera feeds" },
      { label: "Alerts", to: "/incidents", icon: Bell, roles: ALL, phase: 3, description: "Review and resolve alerts" },
      { label: "Shift handover", to: "/handover", icon: ClipboardList, roles: ALL, phase: 9, description: "What the next shift needs to know" },
    ],
  },
  {
    title: "Insights",
    items: [
      { label: "Analytics", to: "/analytics", icon: BarChart3, roles: ["admin", "manager"], phase: 4, description: "Trends and compliance" },
      { label: "Safety Copilot", to: "/copilot", icon: Bot, roles: ALL, phase: 5, description: "Ask questions in plain English" },
      { label: "Reports", to: "/reports", icon: FileText, roles: ["admin", "manager"], phase: 5, description: "Daily and weekly PDFs" },
      { label: "Video analysis", to: "/video", icon: Film, roles: ALL, phase: 6, description: "Check a recorded video" },
    ],
  },
  {
    title: "Manage",
    items: [
      { label: "Cameras & zones", to: "/cameras", icon: Camera, roles: ["admin"], phase: 2, description: "Add cameras, draw zones" },
      { label: "Users", to: "/users", icon: Users, roles: ["admin"], phase: 1, description: "Invite and manage people" },
      { label: "Settings", to: "/settings", icon: Settings, roles: ALL, phase: 6, description: "Thresholds and preferences" },
      { label: "Audit log", to: "/audit", icon: ScrollText, roles: ["admin"], phase: 6, description: "Who did what, and when" },
    ],
  },
];

export function navForRole(role: Role | undefined) {
  if (!role) return [];
  return NAV_SECTIONS.map((s) => ({ ...s, items: s.items.filter((i) => i.roles.includes(role)) })).filter(
    (s) => s.items.length > 0,
  );
}
