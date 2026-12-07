import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";

import { TooltipProvider } from "@/components/ui/tooltip";
import type { User } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

export const makeUser = (overrides: Partial<User> = {}): User => ({
  id: "u1",
  email: "asha@example.com",
  name: "Asha Admin",
  role: "admin",
  is_active: true,
  notification_prefs: { sound: true, email: false, min_severity: "medium" },
  tour_completed: false,
  last_login_at: null,
  created_at: "2026-12-01T10:00:00Z",
  ...overrides,
});

export function signIn(user: User = makeUser()) {
  useAuthStore.getState().setSession("test-token", user);
}

export function signOut() {
  useAuthStore.getState().clear();
}

/** Render routes in memory at a given URL, with React Query and tooltips available. */
export function renderRoutes(routes: RouteObject[], initialPath: string) {
  const router = createMemoryRouter(routes, { initialEntries: [initialPath] });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const utils = render(
    <QueryClientProvider client={qc}>
      <TooltipProvider>
        <RouterProvider router={router} />
      </TooltipProvider>
    </QueryClientProvider>,
  );
  return { ...utils, router };
}

export function renderPage(element: ReactElement, path = "/") {
  return renderRoutes([{ path: "*", element }], path);
}

/** Mock fetch with a function of (url, init) returning [status, body]. */
export function mockFetch(handler: (url: string, init?: RequestInit) => [number, unknown]) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const [status, body] = handler(String(input), init);
    return new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
}
