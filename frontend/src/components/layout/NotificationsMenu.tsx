import { Bell, BellOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

/**
 * Notification bell. Alerts are pushed over WebSocket from Phase 3; until then
 * the panel shows an honest empty state rather than sample data.
 */
export function NotificationsMenu() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Notifications, none unread">
          <Bell />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel>Notifications</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
          <BellOff className="size-6 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm font-medium">You're all caught up</p>
          <p className="text-xs text-muted-foreground">New safety alerts will appear here the moment they are detected.</p>
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
