import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { niceAxis } from "@/components/charts/chart-utils";
import { heatColor } from "@/components/charts/scales";
import { complianceDelta, incidentsDelta } from "@/lib/kpi";
import { formatDuration, formatPct } from "@/lib/format";
import { rangeFor } from "@/lib/range";
import type { Kpis, TrendPoint } from "@/lib/types";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { mockFetch, renderPage, signIn } from "@/test/utils";

const range = { since: "2026-11-29T00:00:00Z", until: "2026-12-06T00:00:00Z", tz: "UTC", camera_id: null };

const kpis = (over: Partial<Kpis> = {}): Kpis => ({
  range,
  incidents: 120,
  incidents_previous: 150,
  by_severity: { critical: 10, high: 50, medium: 40, low: 20 },
  severe: 60,
  open_now: 7,
  incidents_today: 12,
  compliance: 0.8613,
  compliance_previous: 0.84,
  person_frames: 100_000,
  mtta_s: 210,
  mtta_n: 90,
  mttr_s: 1260,
  mttr_n: 70,
  false_positive_rate: 0.125,
  reviewed: 80,
  demo_incidents: 0,
  ...over,
});

const point = (day: number, total: number, compliance: number | null): TrendPoint => ({
  start: `2026-12-0${day}T00:00:00Z`,
  critical: Math.floor(total / 4),
  high: total - Math.floor(total / 4),
  medium: 0,
  low: 0,
  total,
  compliance,
  person_frames: compliance === null ? 0 : 5000,
});

function routes(over: { kpis?: Partial<Kpis>; empty?: boolean } = {}) {
  return mockFetch((url) => {
    if (url.includes("/analytics/kpis")) return [200, kpis(over.kpis)];
    if (url.includes("/analytics/trends"))
      return [200, { range, unit: "day", points: over.empty ? [point(1, 0, null)] : [point(1, 8, 0.85), point(2, 0, null), point(3, 12, 0.9)] }];
    if (url.includes("/analytics/heatmap"))
      return [
        200,
        over.empty
          ? { range, rows: [], max: 0 }
          : {
              range,
              rows: [{ zone_id: "z1", zone_name: "Dock apron", camera_name: "Loading bay", hours: Array.from({ length: 24 }, (_, h) => (h === 10 ? 6 : h === 15 ? 2 : 0)), total: 8 }],
              max: 6,
            },
      ];
    if (url.includes("/analytics/violation-types"))
      return [200, { range, violations: over.empty ? [] : [{ violation: "no_helmet", label: "No helmet", rule: "missing_ppe", incidents: 70, false_positive_rate: 0.1, avg_risk: 64.2 }] }];
    if (url.includes("/analytics/cameras"))
      return [200, { range, cameras: [{ camera_id: "c1", camera_name: "Loading bay", location: "Dock 2", incidents: 70, severe: 40, open: 3, false_positive_rate: 0.1, mtta_s: 150, mttr_s: 1100, compliance: 0.83 }] }];
    if (url.includes("/cameras")) return [200, [{ id: "c1", name: "Loading bay" }]];
    return [200, []];
  });
}

describe("analytics helpers", () => {
  it("formats percentages and durations", () => {
    expect(formatPct(0.8613)).toBe("86.1%");
    expect(formatPct(null)).toBe("No data");
    expect(formatDuration(45)).toBe("45 s");
    expect(formatDuration(210)).toBe("3.5 min");
    expect(formatDuration(7560)).toBe("2.1 h");
  });

  it("picks round axes", () => {
    expect(niceAxis(47)).toEqual({ max: 50, ticks: [0, 10, 20, 30, 40, 50] });
    expect(niceAxis(7).ticks).toEqual([0, 2, 4, 6, 8]);
    expect(niceAxis(0).max).toBe(4);
  });

  it("colours heat cells on one ramp and keeps zero empty", () => {
    expect(heatColor(0, 10)).toBe("var(--muted)");
    expect(heatColor(1, 10)).toBe("var(--seq-1)");
    expect(heatColor(10, 10)).toBe("var(--seq-7)");
  });

  it("says better or worse in words, not colour", () => {
    expect(complianceDelta(kpis(), "last week")).toEqual({ text: "+2.1 pts vs last week", better: true });
    expect(incidentsDelta(kpis(), "last week")).toEqual({ text: "−20% vs last week", better: true });
    expect(incidentsDelta(kpis({ incidents_previous: 0, incidents: 0 }), "x")).toBeNull();
  });

  it("builds ranges ending now", () => {
    const now = new Date("2026-12-06T10:30:20Z");
    const r = rangeFor("7d", now);
    expect(r.to).toBe("2026-12-06T10:31:00.000Z");
    expect(new Date(r.to).getTime() - new Date(r.from).getTime()).toBe(7 * 86_400_000);
  });
});

describe("AnalyticsPage", () => {
  beforeEach(() => signIn());

  it("shows KPIs, charts and the camera comparison", async () => {
    const spy = routes();
    renderPage(<AnalyticsPage />);
    expect(await screen.findByText("86.1%")).toBeInTheDocument();
    expect(screen.getByText("3.5 min")).toBeInTheDocument();
    expect(screen.getByText("21.0 min")).toBeInTheDocument();
    expect(screen.getByText(/−20% vs the previous 7 days/)).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Incidents per day by severity" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Dock apron, 10:00 to 11:00: 6 incidents/ })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /No helmet: 70 incidents/ })).toBeInTheDocument();
    expect(screen.getByText("Dock 2")).toBeInTheDocument();
    expect(screen.queryByText("This range includes demo data")).not.toBeInTheDocument();
    const kpiCall = spy.mock.calls.map(([u]) => String(u)).find((u) => u.includes("/analytics/kpis"))!;
    expect(kpiCall).toMatch(/from=.*&to=.*&tz=/);
  });

  it("flags demo data", async () => {
    routes({ kpis: { demo_incidents: 120 } });
    renderPage(<AnalyticsPage />);
    expect(await screen.findByText("This range includes demo data")).toBeInTheDocument();
  });

  it("every chart has a table view", async () => {
    routes();
    renderPage(<AnalyticsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Show When and where incidents happen as a table" }));
    const row = screen.getByRole("row", { name: /Dock apron/ });
    expect(within(row).getByText("10:00 to 11:00 (6)")).toBeInTheDocument();
  });

  it("filters by camera and remembers it in the URL", async () => {
    const spy = routes();
    const { router } = renderPage(<AnalyticsPage />, "/analytics");
    await screen.findByText("86.1%");
    await userEvent.click(screen.getByRole("combobox", { name: "Camera" }));
    await userEvent.click(await screen.findByRole("option", { name: "Loading bay" }));
    expect(router.state.location.search).toBe("?camera=c1");
    await vi.waitFor(() => expect(spy.mock.calls.some(([u]) => String(u).includes("camera_id=c1"))).toBe(true));
  });

  it("shows calm empty states", async () => {
    routes({ kpis: { incidents: 0, compliance: null, person_frames: 0 }, empty: true });
    renderPage(<AnalyticsPage />);
    expect(await screen.findByText("No compliance data yet")).toBeInTheDocument();
    expect(screen.getAllByText("No incidents in this range").length).toBeGreaterThan(0);
    expect(screen.getByText("No one was seen in a PPE zone")).toBeInTheDocument();
  });
});
