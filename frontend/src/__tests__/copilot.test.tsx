import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { parseBlocks, parseLine, sourceLink } from "@/components/copilot/sources";
import { localToday } from "@/lib/range";
import type { ChatMessage, CopilotSource, Report } from "@/lib/types";
import { CopilotPage } from "@/pages/CopilotPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { makeUser, mockFetch, renderPage, signIn } from "@/test/utils";

const sources: CopilotSource[] = [
  {
    n: 1,
    kind: "document",
    title: "Site SOP · 3. Head protection (p. 2)",
    url: "/api/v1/documents/d1/file#page=2",
    snippet: "If one zone has more than 10 helmet violations in a week, hold a toolbox talk.",
    page: 2,
  },
  { n: 2, kind: "incident", title: "No helmet · Loading bay", url: "/incidents/i1", snippet: "Incident: No helmet", page: null },
  {
    n: 3,
    kind: "query",
    title: "Incident count by zone (violation = no_helmet)",
    url: "/incidents?status=all&since=2026-11-23T00%3A00%3A00%2B00%3A00&violation=no_helmet",
    snippet: "Dock apron: 14, Picking aisle: 3",
    page: null,
  },
];

const answer: ChatMessage = {
  role: "assistant",
  content: "**Dock apron** had the most helmet violations (14) [3].\n- The SOP asks for a toolbox talk [1, 9].",
  created_at: "2026-12-06T10:00:00Z",
  sources,
  cited: [3, 1],
  mode: "llm",
  tool_calls: [{ name: "count_incidents", source: 3, total: 17 }],
  model: "openai/gpt-oss-120b",
};

describe("copilot text helpers", () => {
  it("parses bold text and drops citations that point nowhere", () => {
    const segs = parseLine("**Dock** has 14 [3]. See [1, 9].", new Set([1, 3]));
    expect(segs).toEqual([
      { type: "bold", text: "Dock" },
      { type: "text", text: " has 14 " },
      { type: "cite", n: 3 },
      { type: "text", text: ". See " },
      { type: "cite", n: 1 },
      { type: "text", text: "." },
    ]);
  });

  it("groups bullets into lists", () => {
    expect(parseBlocks("Intro\n- a\n- b\n\n## Head\n1. c")).toEqual([
      { type: "p", text: "Intro" },
      { type: "ul", items: ["a", "b"] },
      { type: "p", text: "Head" },
      { type: "ul", items: ["c"] },
    ]);
  });

  it("opens documents through the API with the token and page, and others in the app", () => {
    signIn();
    expect(sourceLink(sources[0])).toEqual({ href: "/api/v1/documents/d1/file?token=test-token#page=2", external: true });
    expect(sourceLink(sources[2])).toEqual({ href: sources[2].url, external: false });
  });

  it("formats today's date in a given time zone", () => {
    expect(localToday(new Date("2026-12-06T20:00:00Z"), "Asia/Kolkata")).toBe("2026-12-07");
    expect(localToday(new Date("2026-12-06T20:00:00Z"), "UTC")).toBe("2026-12-06");
  });
});

describe("CopilotPage", () => {
  it("asks a suggested question and shows a cited answer whose sources open", async () => {
    signIn(makeUser({ role: "officer" }));
    let asked: unknown = null;
    mockFetch((url, init) => {
      if (url.includes("/copilot/status")) return [200, { llm: true, model: "openai/gpt-oss-120b", documents: 1, indexed_chunks: 40 }];
      if (url.includes("/copilot/chat")) {
        asked = JSON.parse(String(init?.body));
        return [200, { session_id: "s1", message: answer }];
      }
      if (url.includes("/copilot/sessions/s1"))
        return [200, { id: "s1", title: "Which zone", updated_at: answer.created_at, message_count: 2, messages: [{ ...answer, role: "user", content: "Which zone had the most helmet violations last week and what does the SOP say?", sources: [], cited: [] }, answer] }];
      if (url.includes("/copilot/sessions")) return [200, []];
      return [200, []];
    });
    renderPage(<CopilotPage />, "/copilot");
    await userEvent.click(await screen.findByRole("button", { name: /most helmet violations last week/ }));

    expect(await screen.findByText("Dock apron", { selector: "strong" })).toBeInTheDocument();
    expect(asked).toMatchObject({ message: expect.stringContaining("helmet violations"), tz: expect.any(String) });
    // Citation buttons for valid sources only; [9] is dropped.
    expect(screen.getByRole("button", { name: /^Source 3:/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Source 1:/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Source 9/ })).not.toBeInTheDocument();
    // Cited sources are listed and each opens; the uncited incident is behind "show more".
    const doc = screen.getByRole("link", { name: /Site SOP/ });
    expect(doc).toHaveAttribute("href", "/api/v1/documents/d1/file?token=test-token#page=2");
    expect(doc).toHaveAttribute("target", "_blank");
    expect(screen.getByRole("link", { name: /Incident count by zone/ })).toHaveAttribute("href", sources[2].url);
    expect(screen.queryByRole("link", { name: /No helmet · Loading bay/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Show 1 more retrieved passage/ }));
    expect(screen.getByRole("link", { name: /No helmet · Loading bay/ })).toHaveAttribute("href", "/incidents/i1");
    expect(screen.getByText(/Written by openai\/gpt-oss-120b · counted in the database/)).toBeInTheDocument();
  });

  it("explains sources-only mode and gives the question back when the request fails", async () => {
    signIn(makeUser({ role: "manager" }));
    mockFetch((url) => {
      if (url.includes("/copilot/status")) return [200, { llm: false, model: null, documents: 0, indexed_chunks: 0 }];
      if (url.includes("/copilot/chat")) return [503, { error: { code: "llm_unavailable", message: "The language model is unavailable right now." } }];
      return [200, []];
    });
    renderPage(<CopilotPage />, "/copilot");
    expect(await screen.findByText(/Add GROQ_API_KEY/)).toBeInTheDocument();
    const box = screen.getByLabelText("Ask the Copilot");
    await userEvent.type(box, "how many falls today{Enter}");
    await waitFor(() => expect(box).toHaveValue("how many falls today"));
  });

  it("lets managers upload documents, and officers only read them", async () => {
    signIn(makeUser({ role: "officer" }));
    mockFetch((url) => {
      if (url.includes("/copilot/status")) return [200, { llm: true, model: "m", documents: 0, indexed_chunks: 0 }];
      return [200, []];
    });
    renderPage(<CopilotPage />, "/copilot");
    await userEvent.click(await screen.findByRole("button", { name: /Documents/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Ask a manager to upload/)).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Document")).not.toBeInTheDocument();
  });

  it("rejects the wrong file type before uploading", async () => {
    signIn(makeUser({ role: "manager" }));
    const fetchMock = mockFetch((url) => {
      if (url.includes("/copilot/status")) return [200, { llm: true, model: "m", documents: 0, indexed_chunks: 0 }];
      return [200, []];
    });
    renderPage(<CopilotPage />, "/copilot");
    await userEvent.click(await screen.findByRole("button", { name: /Documents/ }));
    const input = await screen.findByLabelText("Document");
    await userEvent.upload(input, new File(["x"], "notes.docx", { type: "application/msword" }), { applyAccept: false });
    expect(await screen.findByText(/Choose a PDF, Markdown/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(fetchMock.mock.calls.some(([u, i]) => String(u).endsWith("/documents") && i?.method === "POST")).toBe(false);
  });
});

const report = (over: Partial<Report> = {}): Report => ({
  id: "r1",
  kind: "weekly",
  title: "Weekly safety report",
  period_label: "Week of 23 November 2026 to 29 November 2026",
  since: "2026-11-22T18:30:00Z",
  until: "2026-11-29T18:30:00Z",
  tz: "Asia/Kolkata",
  status: "ready",
  error: null,
  created_at: "2026-12-06T10:00:00Z",
  finished_at: "2026-12-06T10:00:05Z",
  requested_by_name: "Maya Manager",
  has_pdf: true,
  mismatches: 0,
  narrative_source: "template",
  validation: { source: "template", model: null, numbers_checked: 9, mismatches: [], attempts: [] },
  narrative: null,
  ...over,
});

describe("ReportsPage", () => {
  it("lists reports with the validator result and a PDF link", async () => {
    signIn(makeUser({ role: "manager" }));
    mockFetch(() => [200, [report(), report({ id: "r2", status: "running", has_pdf: false, mismatches: null }), report({ id: "r3", status: "failed", error: "boom", has_pdf: false, mismatches: null })]]);
    renderPage(<ReportsPage />, "/reports");
    expect(await screen.findAllByText("9 numbers checked, 0 mismatches")).not.toHaveLength(0);
    expect(screen.getByRole("link", { name: /Open PDF/ })).toHaveAttribute("href", "/api/v1/reports/r1/pdf?token=test-token");
    expect(screen.getByText("Generating")).toBeInTheDocument();
    expect(screen.getByText(/Failed: boom/)).toBeInTheDocument();
  });

  it("generates a weekly report for the chosen day", async () => {
    signIn(makeUser({ role: "manager" }));
    let body: unknown = null;
    mockFetch((_url, init) => {
      if (init?.method === "POST") {
        body = JSON.parse(String(init.body));
        return [202, report({ status: "queued" })];
      }
      return [200, []];
    });
    renderPage(<ReportsPage />, "/reports");
    expect(await screen.findByText("No reports yet")).toBeInTheDocument();
    const day = screen.getByLabelText("Any day in the week");
    await userEvent.clear(day);
    await userEvent.type(day, "2026-11-25");
    await userEvent.click(screen.getByRole("button", { name: /Generate PDF/ }));
    await waitFor(() => expect(body).toMatchObject({ kind: "weekly", day: "2026-11-25" }));
  });

  it("refuses a future date", async () => {
    signIn(makeUser({ role: "manager" }));
    mockFetch(() => [200, []]);
    renderPage(<ReportsPage />, "/reports");
    const day = await screen.findByLabelText("Any day in the week");
    await userEvent.clear(day);
    await userEvent.type(day, "2999-01-01");
    await userEvent.click(screen.getByRole("button", { name: /Generate PDF/ }));
    expect(await screen.findByText("Pick today or an earlier date.")).toBeInTheDocument();
  });
});
