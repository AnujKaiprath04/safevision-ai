import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { UsersPage } from "@/pages/UsersPage";
import { makeUser, mockFetch, renderPage, signIn } from "@/test/utils";

describe("UsersPage", () => {
  beforeEach(() => signIn());

  it("lists users from the API", async () => {
    mockFetch(() => [
      200,
      { items: [makeUser(), makeUser({ id: "u2", name: "Owen Officer", role: "officer", is_active: false })], total: 2, page: 1, page_size: 10 },
    ]);
    renderPage(<UsersPage />);
    expect(await screen.findByText("Owen Officer")).toBeInTheDocument();
    expect(screen.getByText("Deactivated")).toBeInTheDocument();
    expect(screen.getByText("2 users")).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    mockFetch(() => [200, { items: [], total: 0, page: 1, page_size: 10 }]);
    renderPage(<UsersPage />);
    expect(await screen.findByText("No users yet")).toBeInTheDocument();
  });

  it("shows an error state with retry", async () => {
    let fail = true;
    mockFetch(() => (fail ? [500, { error: { code: "internal_error", message: "Something went wrong." } }] : [200, { items: [makeUser()], total: 1, page: 1, page_size: 10 }]));
    renderPage(<UsersPage />);
    expect(await screen.findByText("We couldn't load this")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Asha Admin")).toBeInTheDocument();
  });

  it("validates the add-user form", async () => {
    mockFetch(() => [200, { items: [], total: 0, page: 1, page_size: 10 }]);
    renderPage(<UsersPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Add user" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add user" }));
    expect(within(dialog).getByText("Enter a name")).toBeInTheDocument();
    expect(within(dialog).getByText("Enter a valid email address")).toBeInTheDocument();
  });
});
