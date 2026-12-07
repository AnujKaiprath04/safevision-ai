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

  it("links every page now that all phases are built", () => {
    signIn();
    renderRoutes(routes, "/dashboard");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    expect(within(nav).getByRole("link", { name: /Video analysis/ })).toHaveAttribute("href", "/video");
    expect(within(nav).getByRole("link", { name: /Audit log/ })).toHaveAttribute("href", "/audit");
    expect(within(nav).queryByText("Soon")).not.toBeInTheDocument();
  });

  it("gives officers Settings but not the audit log", () => {
    signIn(makeUser({ role: "officer", name: "Owen Officer" }));
    renderRoutes(routes, "/dashboard");
    const nav = screen.getAllByRole("navigation", { name: "Main" })[0];
    expect(within(nav).getByRole("link", { name: /Settings/ })).toBeInTheDocument();
    expect(within(nav).queryByText("Audit log")).not.toBeInTheDocument();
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
