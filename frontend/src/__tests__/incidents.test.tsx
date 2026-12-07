import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AppShell } from "@/components/layout/AppShell";
import { RiskBreakdown } from "@/components/incidents/RiskBreakdown";
import { SeverityBadge } from "@/components/incidents/SeverityBadge";
import { Toaster } from "@/components/ui/sonner";
import { backoffMs, socketUrl } from "@/hooks/useAlertStream";
import { timeAgo } from "@/lib/time";
import type { Incident, IncidentSummary } from "@/lib/types";
import { IncidentDetailPage } from "@/pages/IncidentDetailPage";
import { IncidentsPage } from "@/pages/IncidentsPage";
import { useAlertsStore } from "@/stores/alerts";
import { FakeWebSocket } from "@/test/setup";
import { makeUser, mockFetch, renderPage, renderRoutes, signIn } from "@/test/utils";

const summary = (over: Partial<IncidentSummary> = {}): IncidentSummary => ({
  id: "i1",
  camera_id: "c1",
  camera_name: "Gate 1",
  zone_id: "z1",
  zone_name: "Work area",
  rule: "missing_ppe",
  violation: "no_helmet",
  title: "No helmet",
  severity: "high",
  risk_score: 62,
  status: "open",
  confidence: 0.81,
  detected_at: new Date().toISOString(),
  last_seen: new Date().toISOString(),
  sightings: 4,
  has_heatmap: true,
  ...over,
});

const detail = (over: Partial<Incident> = {}): Incident => ({
  ...summary(),
  zone_type: "ppe_required",
  track_id: 5,
  bbox: [0.1, 0.1, 0.2, 0.2],
  person_bbox: [0.05, 0.05, 0.3, 0.9],
  risk: {
    score: 62,
    severity: "high",
    factors: [
      { name: "hazard", label: "Hazard", value: 0.8, weight: 0.35, contribution: 28, detail: "no helmet is rated 0.80 of 1" },
      { name: "zone", label: "Zone criticality", value: 0.75, weight: 0.25, contribution: 18.8, detail: "Zone criticality 4 of 5" },
      { name: "repeat", label: "Repeat violations", value: 0, weight: 0.15, contribution: 0, detail: "0 earlier" },
      { name: "confidence", label: "Detector confidence", value: 0.81, weight: 0.15, contribution: 12.2, detail: "81%" },
      { name: "persistence", label: "Persistence", value: 0.06, weight: 0.1, contribution: 0.6, detail: "0.6 s" },
    ],
  },
  first_seen: new Date().toISOString(),
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  rule_trace: ["Detected no_helmet (81% confidence)", "Matched to person #5", "Risk 62 (high): see the breakdown"],
  model_version: "ppe-yolov8n",
  xai: { method: "EigenCAM", evidence_share: 0.31, attention_lift: 6.2, compute_ms: 180 },
  timings: { persistence_s: 0.6 },
  delivery: { latency_ms: 412, delivered_at: new Date().toISOString() },
  history: [{ action: "created", at: new Date().toISOString(), by: null, by_name: "SafeVision", note: null }],
  ...over,
});

describe("incident helpers", () => {
  it("builds the socket URL and backs off up to 30 s", () => {
    expect(socketUrl("a b")).toBe(`ws://${window.location.host}/api/v1/ws?token=a%20b`);
    expect([1, 2, 3, 6, 10].map(backoffMs)).toEqual([1000, 2000, 4000, 30000, 30000]);
  });

  it("formats relative times", () => {
    const now = Date.parse("2026-12-06T12:00:00Z");
    expect(timeAgo("2026-12-06T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-12-06T11:55:00Z", now)).toBe("5 min ago");
    expect(timeAgo("2026-12-06T09:00:00Z", now)).toBe("3 h ago");
  });

  it("severity badge always has text, not just colour", () => {
    renderPage(<SeverityBadge severity="critical" score={88} />);
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("· 88")).toBeInTheDocument();
  });

  it("risk breakdown lists each factor and the total", () => {
    renderPage(<RiskBreakdown factors={detail().risk.factors} score={62} />);
    expect(screen.getByText("Hazard")).toBeInTheDocument();
    expect(screen.getByText("+28.0")).toBeInTheDocument();
    expect(screen.getByText("62")).toBeInTheDocument();
  });
});

describe("IncidentsPage", () => {
  beforeEach(() => signIn());

  it("lists open incidents with severity and links to the detail page", async () => {
    const spy = mockFetch((url) => (url.includes("/incidents") ? [200, { items: [summary()], total: 1, page: 1, page_size: 15 }] : [200, []]));
    renderPage(<IncidentsPage />);
    const link = await screen.findByRole("link", { name: "No helmet" });
    expect(link).toHaveAttribute("href", "/incidents/i1");
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(spy.mock.calls.some(([u]) => String(u).includes("status=active"))).toBe(true);
  });

  it("shows a calm empty state when nothing is open", async () => {
    mockFetch((url) => (url.includes("/incidents") ? [200, { items: [], total: 0, page: 1, page_size: 15 }] : [200, []]));
    renderPage(<IncidentsPage />);
    expect(await screen.findByText("Nothing needs attention")).toBeInTheDocument();
  });

  it("switches status tab and sends the filter", async () => {
    const spy = mockFetch((url) => (url.includes("/incidents") ? [200, { items: [], total: 0, page: 1, page_size: 15 }] : [200, []]));
    renderPage(<IncidentsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: "Resolved" }));
    await screen.findByText("No alerts match");
    expect(spy.mock.calls.some(([u]) => String(u).includes("status=resolved"))).toBe(true);
  });
});

describe("IncidentDetailPage", () => {
  const routes = [{ path: "/incidents/:incidentId", element: <IncidentDetailPage /> }];

  it("shows the rule trace, risk breakdown and XAI summary", async () => {
    signIn();
    mockFetch(() => [200, detail()]);
    renderRoutes(routes, "/incidents/i1");
    expect(await screen.findByRole("heading", { name: "No helmet" })).toBeInTheDocument();
    expect(screen.getByText("Matched to person #5")).toBeInTheDocument();
    expect(screen.getByText("Zone criticality")).toBeInTheDocument();
    expect(screen.getByText("412 ms")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Heatmap" }));
    expect(screen.getByText("31%")).toBeInTheDocument();
  });

  it("resolves with a note in two clicks from the page", async () => {
    signIn(makeUser({ role: "officer" }));
    const spy = mockFetch((_u, init) =>
      init?.method === "POST" ? [200, detail({ status: "resolved", history: [] })] : [200, detail()],
    );
    renderRoutes(routes, "/incidents/i1");
    await userEvent.click(await screen.findByRole("button", { name: "Resolve" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Note"), "Helmet issued");
    await userEvent.click(within(dialog).getByRole("button", { name: "Resolve" }));
    const post = spy.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post![1]!.body))).toEqual({ action: "resolve", note: "Helmet issued" });
    expect(await screen.findByText("Resolved")).toBeInTheDocument();
    // Officers cannot reopen.
    expect(screen.queryByRole("button", { name: "Reopen" })).not.toBeInTheDocument();
  });

  it("shows a not-found state", async () => {
    signIn();
    mockFetch(() => [404, { error: { code: "not_found", message: "Incident not found" } }]);
    renderRoutes(routes, "/incidents/zzz");
    expect(await screen.findByRole("heading", { name: "Incident not found" })).toBeInTheDocument();
  });
});

describe("live alert stream", () => {
  it("connects, shows a toast and fills the notification bell", async () => {
    signIn();
    useAlertsStore.setState({ recent: [], unread: 0, soundOn: false });
    mockFetch(() => [200, []]);
    renderRoutes([{ element: <><AppShell /><Toaster /></>, children: [{ path: "/dashboard", element: <p>Home</p> }] }], "/dashboard");
    const ws = FakeWebSocket.instances.at(-1)!;
    expect(ws.url).toContain("/api/v1/ws?token=test-token");
    act(() => ws.open());
    act(() =>
      ws.emit({
        type: "incident.created",
        published_at: new Date().toISOString(),
        incident: { ...summary({ id: "i9", severity: "critical", title: "Person down", risk_score: 91 }) },
      }),
    );
    expect(await screen.findByText("Critical: Person down")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Notifications, 1 unread" })).toBeInTheDocument();
    expect(useAlertsStore.getState().recent[0]!.id).toBe("i9");
  });
});

describe("notification bell after a reload", () => {
  it("falls back to the newest alerts that still need attention", async () => {
    signIn();
    useAlertsStore.setState({ recent: [], unread: 0, soundOn: false });
    mockFetch((url) => (url.includes("/incidents?") ? [200, { items: [summary({ title: "No vest" })], total: 1, page: 1, page_size: 8 }] : [200, []]));
    renderRoutes([{ element: <AppShell />, children: [{ path: "/dashboard", element: <p>Home</p> }] }], "/dashboard");
    await userEvent.click(screen.getByRole("button", { name: "Notifications, none unread" }));
    expect(await screen.findByRole("menuitem", { name: /No vest/ })).toBeInTheDocument();
  });
});
