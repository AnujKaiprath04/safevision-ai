import { screen } from "@testing-library/react";

import { RequireAuth, RequireRole } from "@/components/auth/Guards";
import { useAuthStore } from "@/stores/auth";
import { makeUser, renderRoutes, signIn, signOut } from "@/test/utils";

const routes = [
  { path: "/login", element: <p>Login page</p> },
  { path: "/403", element: <p>Forbidden page</p> },
  {
    element: <RequireAuth />,
    children: [
      { path: "/dashboard", element: <p>Dashboard page</p> },
      { element: <RequireRole roles={["admin"]} />, children: [{ path: "/users", element: <p>Users page</p> }] },
    ],
  },
];

describe("route guards", () => {
  it("shows a spinner while the session is being restored", () => {
    useAuthStore.setState({ status: "loading", user: null, accessToken: null });
    renderRoutes(routes, "/dashboard");
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("sends signed-out users to login", () => {
    signOut();
    renderRoutes(routes, "/dashboard");
    expect(screen.getByText("Login page")).toBeInTheDocument();
  });

  it("lets signed-in users through", () => {
    signIn(makeUser({ role: "officer" }));
    renderRoutes(routes, "/dashboard");
    expect(screen.getByText("Dashboard page")).toBeInTheDocument();
  });

  it("blocks officers from admin-only pages", () => {
    signIn(makeUser({ role: "officer" }));
    renderRoutes(routes, "/users");
    expect(screen.getByText("Forbidden page")).toBeInTheDocument();
  });

  it("allows admins on admin-only pages", () => {
    signIn(makeUser({ role: "admin" }));
    renderRoutes(routes, "/users");
    expect(screen.getByText("Users page")).toBeInTheDocument();
  });
});
