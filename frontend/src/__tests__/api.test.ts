import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/stores/auth";
import { makeUser, mockFetch, signIn } from "@/test/utils";

describe("api client", () => {
  beforeEach(() => signIn());

  it("sends the bearer token and parses JSON", async () => {
    const spy = mockFetch(() => [200, { ok: true }]);
    await expect(api("/thing")).resolves.toEqual({ ok: true });
    const headers = spy.mock.calls[0][1]!.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer test-token");
  });

  it("turns the backend error format into ApiError with field errors", async () => {
    mockFetch(() => [
      422,
      {
        error: {
          code: "validation_error",
          message: "Some fields are invalid",
          details: [{ field: "password", message: "Value error, Too short" }],
          request_id: "abc",
        },
      },
    ]);
    const err = (await api("/users", { method: "POST", body: {} }).catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("validation_error");
    expect(err.requestId).toBe("abc");
    expect(err.fieldErrors).toEqual({ password: "Too short" });
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    let calls = 0;
    const spy = mockFetch((url) => {
      if (url.endsWith("/auth/refresh")) return [200, { access_token: "new-token", user: makeUser() }];
      calls += 1;
      return calls === 1 ? [401, { error: { code: "token_expired", message: "expired" } }] : [200, { ok: 1 }];
    });
    await expect(api("/thing")).resolves.toEqual({ ok: 1 });
    expect(useAuthStore.getState().accessToken).toBe("new-token");
    const lastHeaders = spy.mock.calls.at(-1)![1]!.headers as Record<string, string>;
    expect(lastHeaders.Authorization).toBe("Bearer new-token");
  });

  it("signs the user out when refresh fails", async () => {
    mockFetch((url) =>
      url.endsWith("/auth/refresh")
        ? [401, { error: { code: "no_refresh_token", message: "Please sign in again" } }]
        : [401, { error: { code: "token_expired", message: "Your session has expired" } }],
    );
    await expect(api("/thing")).rejects.toMatchObject({ status: 401 });
    expect(useAuthStore.getState().status).toBe("anonymous");
  });

  it("reports network failures in plain language", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api("/thing")).rejects.toMatchObject({ code: "network_error" });
  });
});
