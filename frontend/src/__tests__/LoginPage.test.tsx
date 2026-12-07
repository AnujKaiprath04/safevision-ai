import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { LoginPage } from "@/pages/LoginPage";
import { useAuthStore } from "@/stores/auth";
import { makeUser, mockFetch, renderRoutes, signOut } from "@/test/utils";

const routes = [
  { path: "/login", element: <LoginPage /> },
  { path: "/dashboard", element: <p>Dashboard page</p> },
];

describe("LoginPage", () => {
  beforeEach(() => signOut());

  it("validates fields before calling the API", async () => {
    const spy = mockFetch(() => [200, {}]);
    renderRoutes(routes, "/login");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByText("Enter a valid email address")).toBeInTheDocument();
    expect(screen.getByText("Enter your password")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(spy).not.toHaveBeenCalled();
  });

  it("signs in and goes to the dashboard", async () => {
    mockFetch(() => [200, { access_token: "t", token_type: "bearer", expires_at: "", user: makeUser() }]);
    renderRoutes(routes, "/login");
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Passw0rd1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Dashboard page")).toBeInTheDocument();
    expect(useAuthStore.getState().status).toBe("authenticated");
  });

  it("shows the server's error message on bad credentials", async () => {
    mockFetch(() => [401, { error: { code: "invalid_credentials", message: "Incorrect email or password" } }]);
    renderRoutes(routes, "/login");
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password");
  });

  it("tells the user how long to wait when rate limited", async () => {
    mockFetch(() => [429, { error: { code: "rate_limited", message: "Too many attempts.", details: { retry_after: 42 } } }]);
    renderRoutes(routes, "/login");
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 42 seconds");
  });
});
