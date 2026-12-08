import { Compass, LogOut, Settings, UserRound } from "lucide-react";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useLogout } from "@/hooks/useAuth";
import { initials } from "@/lib/format";
import { ROLE_LABELS } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";
import { useTourStore } from "@/stores/tour";

export function UserMenu() {
  const user = useAuthStore((s) => s.user);
  const logout = useLogout();
  const restartTour = useTourStore((s) => s.restart);
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="h-9 gap-2 px-2" aria-label={`Account menu for ${user.name}`}>
          <span className="flex size-7 items-center justify-center bg-accent-gradient rounded-full text-xs font-semibold text-primary-foreground shadow-sm shadow-primary/30">
            {initials(user.name)}
          </span>
          <span className="hidden text-sm font-medium lg:inline">{user.name}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="space-y-0.5">
          <p className="truncate">{user.name}</p>
          <p className="truncate text-xs font-normal text-muted-foreground">{user.email}</p>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled>
          <UserRound /> {ROLE_LABELS[user.role]}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => navigate("/settings")}>
          <Settings /> Settings
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={restartTour}>
          <Compass /> Restart tour
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => logout.mutate()}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
