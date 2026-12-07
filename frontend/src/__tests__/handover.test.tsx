import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Handover } from "@/lib/types";
import { HandoverPage } from "@/pages/HandoverPage";
import { makeUser, mockFetch, renderPage, signIn } from "@/test/utils";

const ready: Handover = {
  id: "h1",
  source: "schedule",
  shift_label: "Shift Mon 07 Dec 2026, 06:00 to 14:00",
  shift_start: "2026-12-07T00:30:00Z",
  shift_end: "2026-12-07T08:30:00Z",
  until: "2026-12-07T08:30:00Z",
  tz: "Asia/Kolkata",
  status: "ready",
  error: null,
  created_at: "2026-12-07T08:33:00Z",
  finished_at: "2026-12-07T08:33:01Z",
  requested_by_name: "Scheduled",
  facts: {
    incidents: 5,
    severe: 2,
    by_severity: { critical: 1, high: 1, medium: 2, low: 1 },
    previous_shift_incidents: 3,
    violations: [{ label: "No helmet", incidents: 3 }],
    hotspots: [{ zone: "Dock apron", camera: "Loading bay", incidents: 4, severe: 2 }],
    closed_in_shift: 1,
    false_positives_in_shift: 1,
    open_at_end: 2,
    unacknowledged_at_end: 1,
    severe_open_at_end: 1,
    oldest_open_age_s: 25200,
    open_items: [
      {
        id: "i1",
        title: "No helmet",
        severity: "critical",
        risk_score: 80,
        zone: "Dock apron",
        camera: "Loading bay",
        detected_label: "Mon 07:00",
        age_s: 25200,
        acknowledged: false,
      },
    ],
  },
  narrative: {
    summary: "5 incidents, 2 still open at handover.",
    highlights: ["Most common: no helmet (3)."],
    recommendations: ["Acknowledge the unacknowledged incidents first (1)."],
  },
  validation: { source: "template", model: null, numbers_checked: 12, mismatches: [], attempts: [] },
  received_by_name: null,
  received_at: null,
  received_note: null,
};

describe("Shift handover page", () => {
  it("shows what is open at handover and records who received it", async () => {
    signIn(makeUser({ role: "officer" }));
    let body: unknown = null;
    mockFetch((url, init) => {
      if (url.endsWith("/handovers/h1/receive")) {
        body = JSON.parse(String(init?.body));
        return [200, { ...ready, received_at: "2026-12-07T08:40:00Z", received_by_name: "Olivia Officer", received_note: "On it" }];
      }
      return [200, [ready]];
    });
    renderPage(<HandoverPage />, "/handover");
    expect(await screen.findByRole("heading", { name: ready.shift_label })).toBeInTheDocument();
    expect(screen.getByText("12 numbers checked, 0 mismatches")).toBeInTheDocument();
    expect(screen.getByText("Open at handover").nextSibling).toHaveTextContent("2");
    expect(screen.getByRole("link", { name: "No helmet" })).toHaveAttribute("href", "/incidents/i1");
    expect(screen.getByText("Acknowledge the unacknowledged incidents first (1).")).toBeInTheDocument();
    expect(screen.getByText("Not yet received")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Note (optional)"), "On it");
    await userEvent.click(screen.getByRole("button", { name: /Mark as received/ }));
    await waitFor(() => expect(body).toEqual({ note: "On it" }));
  });

  it("has an empty state and can summarise the shift so far", async () => {
    signIn(makeUser({ role: "officer" }));
    let posted: unknown = null;
    mockFetch((_url, init) => {
      if (init?.method === "POST") {
        posted = JSON.parse(String(init.body));
        return [202, { ...ready, id: "h2", status: "queued", source: "manual" }];
      }
      return [200, []];
    });
    renderPage(<HandoverPage />, "/handover");
    expect(await screen.findByText("No handover summaries yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Summarise this shift so far/ }));
    await waitFor(() => expect(posted).toEqual({ shift: "current" }));
  });
});
