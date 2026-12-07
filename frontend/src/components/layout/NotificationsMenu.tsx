import { Bell, BellOff, Volume2, VolumeX } from "lucide-react";
import { Link } from "react-router";

import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useIncidents } from "@/hooks/useIncidents";
import { timeAgo } from "@/lib/time";
import { useAlertsStore } from "@/stores/alerts";

/**
 * Bell with the alerts that arrived over the WebSocket while this tab was open.
 * After a reload that list is empty, so it falls back to the newest alerts still needing attention.
 */
export function NotificationsMenu() {
  const { recent, unread, soundOn, socket, markRead, setSound } = useAlertsStore();
  const open = useIncidents({ status: "active", page_size: 8, sort: "-detected_at" });
  const items =
    recent.length > 0
      ? recent.slice(0, 8)
      : (open.data?.items ?? []).map((i) => ({ ...i, receivedAt: i.detected_at }));
  const label = unread ? `Notifications, ${unread} unread` : "Notifications, none unread";
  return (
    <DropdownMenu onOpenChange={(open) => open && markRead()}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={label} className="relative">
          <Bell />
          {unread > 0 && (
            <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-sev-critical px-1 text-[10px] font-semibold text-white tabular-nums">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <div className="flex items-center justify-between pr-1">
          <DropdownMenuLabel>Notifications</DropdownMenuLabel>
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            aria-label={soundOn ? "Turn alert sound off" : "Turn alert sound on"}
            aria-pressed={soundOn}
            onClick={(e) => {
              e.preventDefault();
              setSound(!soundOn);
            }}
          >
            {soundOn ? <Volume2 /> : <VolumeX />}
          </Button>
        </div>
        {socket !== "live" && (
          <p className="px-2 pb-2 text-xs text-muted-foreground" role="status">
            {socket === "connecting" ? "Connecting to live alerts…" : "Live alerts disconnected. Reconnecting…"}
          </p>
        )}
        <DropdownMenuSeparator />
        {items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
            <BellOff className="size-6 text-muted-foreground" aria-hidden="true" />
            <p className="text-sm font-medium">You're all caught up</p>
            <p className="text-xs text-muted-foreground">New safety alerts will appear here the moment they are detected.</p>
          </div>
        ) : (
          items.map((a) => (
            <DropdownMenuItem key={a.id} asChild>
              <Link to={`/incidents/${a.id}`} className="flex items-start justify-between gap-2">
                <span className="min-w-0">
                  <span className="block truncate font-medium">{a.title}</span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {[a.camera_name, a.zone_name].filter(Boolean).join(" · ")} · {timeAgo(a.receivedAt)}
                  </span>
                </span>
                <SeverityBadge severity={a.severity} />
              </Link>
            </DropdownMenuItem>
          ))
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/incidents" className="justify-center text-sm font-medium">
            View all alerts
          </Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
