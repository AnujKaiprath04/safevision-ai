import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AppShell } from "@/components/layout/AppShell";
import { makeUser, renderRoutes, signIn } from "@/test/utils";

const routes = [
  {
    element: <AppShell />,
    children: [
      { path: "/dashboard", element: <p>Dashboard content</p> },
      { path: "/users", element: <p>Users content</p> },
    ],
  },
];

describe("AppShell", () => {
  it("shows admin-only navigation to admins", () => {
    signIn(makeUser({ role: "admin" }));
    renderRoutes(routes, "/dashboard");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    expect(within(nav).getByRole("link", { name: /Users/ })).toBeInTheDocument();
  });

  it("hides admin-only navigation from officers", () => {
    signIn(makeUser({ role: "officer", name: "Owen Officer" }));
    renderRoutes(routes, "/dashboard");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    expect(within(nav).queryByText("Users")).not.toBeInTheDocument();
    expect(within(nav).queryByText("Cameras & zones")).not.toBeInTheDocument();
  });

  it("marks pages from later phases as coming soon, not as links", () => {
    signIn();
    renderRoutes(routes, "/dashboard");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    expect(within(nav).queryByRole("link", { name: /Safety Copilot/ })).not.toBeInTheDocument();
    expect(within(nav).getByText("Safety Copilot").closest("[aria-disabled]")).toHaveAttribute("aria-disabled", "true");
  });

  it("search jumps to a page with the keyboard", async () => {
    signIn();
    renderRoutes(routes, "/dashboard");
    const search = screen.getByRole("combobox", { name: "Search pages" });
    await userEvent.type(search, "users{Enter}");
    expect(await screen.findByText("Users content")).toBeInTheDocument();
  });

  it("collapses the sidebar", async () => {
    signIn();
    renderRoutes(routes, "/dashboard");
    await userEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
  });
});
