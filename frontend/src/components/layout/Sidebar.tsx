import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { NavLink } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { CURRENT_PHASE, type NavItem, navForRole } from "@/config/nav";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";
import { useUiStore } from "@/stores/ui";

import { Logo } from "./Logo";

function NavEntry({ item, collapsed, onNavigate }: { item: NavItem; collapsed: boolean; onNavigate?: () => void }) {
  const Icon = item.icon;
  const available = item.phase <= CURRENT_PHASE;
  const base = "flex h-10 items-center gap-3 rounded-xl px-3 text-sm transition-all duration-200";

  const content = available ? (
    <NavLink
      to={item.to}
      onClick={onNavigate}
      data-tour={`nav-${item.to.slice(1)}`}
      className={({ isActive }) =>
        cn(
          base,
          isActive
            ? "bg-accent-gradient font-medium text-primary-foreground shadow-md shadow-primary/25"
            : "text-sidebar-foreground hover:translate-x-0.5 hover:bg-white/60 dark:hover:bg-white/[0.06]",
          collapsed && "justify-center px-0",
        )
      }
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {collapsed ? <span className="sr-only">{item.label}</span> : <span className="truncate">{item.label}</span>}
    </NavLink>
  ) : (
    // Pages from later phases are visible so the layout is complete, but clearly not clickable yet.
    <span
      aria-disabled="true"
      className={cn(base, "cursor-not-allowed text-muted-foreground/70", collapsed && "justify-center px-0")}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {collapsed ? (
        <span className="sr-only">{item.label} (coming soon)</span>
      ) : (
        <>
          <span className="truncate">{item.label}</span>
          <Badge variant="muted" className="ml-auto">
            Soon
          </Badge>
        </>
      )}
    </span>
  );

  if (!collapsed) return content;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{content}</TooltipTrigger>
      <TooltipContent side="right">
        {item.label}
        {!available && " (coming soon)"}
      </TooltipContent>
    </Tooltip>
  );
}

/** Navigation links grouped by section, filtered to the user's role. */
export function SidebarNav({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const role = useAuthStore((s) => s.user?.role);
  return (
    <nav aria-label="Main" className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
      {navForRole(role).map((section) => (
        <div key={section.title} className="space-y-1">
          {!collapsed && (
            <p className="px-3 pb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">{section.title}</p>
          )}
          {section.items.map((item) => (
            <NavEntry key={item.to} item={item} collapsed={collapsed} onNavigate={onNavigate} />
          ))}
        </div>
      ))}
    </nav>
  );
}

/** Desktop sidebar (hidden below the md breakpoint, where the drawer is used). */
export function Sidebar() {
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggle = useUiStore((s) => s.toggleSidebar);
  return (
    <aside
      className={cn(
        "sticky top-0 hidden h-svh shrink-0 p-3 pr-0 transition-[width] duration-200 md:flex",
        collapsed ? "w-[5.25rem]" : "w-[17rem]",
      )}
    >
      <div className="glass flex min-h-0 flex-1 flex-col overflow-hidden rounded-3xl border border-sidebar-border bg-sidebar">
      <div className={cn("flex h-16 items-center px-4", collapsed && "justify-center px-0")}>
        <Logo collapsed={collapsed} />
      </div>
      <SidebarNav collapsed={collapsed} />
      <div className={cn("border-t border-border p-3", collapsed && "flex justify-center")}>
        <Button
          variant="ghost"
          size={collapsed ? "icon" : "sm"}
          onClick={toggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={cn(!collapsed && "w-full justify-start")}
        >
          {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          {!collapsed && "Collapse"}
        </Button>
      </div>
      </div>
    </aside>
  );
}
