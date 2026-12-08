import { Menu } from "lucide-react";
import { useState } from "react";
import { Outlet, useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useAlertStream } from "@/hooks/useAlertStream";

import { GlobalSearch } from "./GlobalSearch";
import { Logo } from "./Logo";
import { NotificationsMenu } from "./NotificationsMenu";
import { OnboardingTour } from "./OnboardingTour";
import { Sidebar, SidebarNav } from "./Sidebar";
import { ThemeToggle } from "./ThemeToggle";
import { UserMenu } from "./UserMenu";

/** Signed-in layout: collapsible sidebar, top bar (search, notifications, profile) and the page. */
export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  useAlertStream();
  return (
    <div className="flex min-h-svh">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <Sidebar />
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SheetDescription className="sr-only">Go to a page</SheetDescription>
          <div className="flex h-16 items-center px-4">
            <Logo />
          </div>
          <SidebarNav onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 px-3 pt-3 sm:px-4 lg:px-5">
          <div className="glass flex h-14 items-center gap-2 rounded-2xl border border-white/60 px-3 dark:border-white/10 sm:px-4">
          <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu" onClick={() => setMobileOpen(true)}>
            <Menu />
          </Button>
          <GlobalSearch />
          <div className="ml-auto flex items-center gap-1">
            <NotificationsMenu />
            <ThemeToggle />
            <UserMenu />
          </div>
          </div>
        </header>
        <main id="main" tabIndex={-1} className="flex-1 px-4 py-6 outline-none sm:px-6 lg:px-8">
          <div key={pathname} className="mx-auto w-full max-w-7xl animate-page-in">
            <Outlet />
          </div>
        </main>
      </div>
      <OnboardingTour />
    </div>
  );
}
