import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AppShell } from "@/components/layout/AppShell";
import type { AuditLog, ModelFile, RuntimeSettings, VideoFinding, VideoJob } from "@/lib/types";
import { AuditLogPage } from "@/pages/AuditLogPage";
import { LandingPage } from "@/pages/LandingPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { VideoAnalysisPage } from "@/pages/VideoAnalysisPage";
import { VideoJobPage } from "@/pages/VideoJobPage";
import { useAuthStore } from "@/stores/auth";
import { makeUser, mockFetch, renderPage, renderRoutes, signIn, signOut } from "@/test/utils";

const values = {
  detect_confidence: 0.25,
  alert_min_confidence: 0.45,
  rule_window_frames: 10,
  rule_min_hits: 6,
  alert_cooldown_seconds: 60,
  near_miss_distance: 1,
  near_miss_depth_check: true,
  enable_heatmaps: true,
  active_model: "ppe-yolov8n.pt",
  risk_weights: { hazard: 0.35, zone: 0.25, repeat: 0.15, confidence: 0.15, persistence: 0.1 },
};
const feedback = { total: 3, with_frame: 2, by_violation: { no_helmet: 2, no_vest: 1 }, last_at: "2026-12-07T08:00:00Z" };
const settings: RuntimeSettings = { ...values, version: 3, updated_at: null, updated_by_name: null, defaults: values };

const models: ModelFile[] = [
  {
    file: "ppe-yolov8n.pt",
    size_mb: 6.2,
    label: "YOLOv8n (CPU, 95 epochs)",
    metrics: { precision: 0.876, recall: 0.7157, map50: 0.7706, map50_95: 0.5442, latency_ms: 37.49, epochs: 95 },
    source: "train run 47619971735",
    active: true,
  },
  {
    file: "ppe-yolo26n.pt",
    size_mb: 5.4,
    label: "YOLO26n baseline",
    metrics: { precision: null, recall: null, map50: 0.6766, map50_95: 0.4628, latency_ms: null, epochs: 7 },
    source: null,
    active: false,
  },
];

describe("Settings page", () => {
  it("lets an admin change a threshold and saves only what changed", async () => {
    signIn(makeUser({ role: "admin" }));
    let patch: unknown = null;
    mockFetch((url, init) => {
      if (url.includes("/models")) return [200, models];
      if (url.includes("/feedback")) return [200, feedback];
      if (url.includes("/settings") && init?.method === "PATCH") {
        patch = JSON.parse(String(init.body));
        return [200, { ...settings, alert_cooldown_seconds: 120, version: 4 }];
      }
      return [200, settings];
    });
    renderPage(<SettingsPage />, "/settings");
    const cooldown = await screen.findByLabelText("Cooldown (seconds)");
    expect(await screen.findByText("YOLOv8n (CPU, 95 epochs)")).toBeInTheDocument();
    expect(await screen.findByText(/No helmet: 2 · No vest: 1/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Download training set/ }).getAttribute("href")).toContain("/feedback/export?token=");
    expect(screen.getByText("0.771")).toBeInTheDocument();
    await userEvent.clear(cooldown);
    await userEvent.type(cooldown, "120");
    await userEvent.click(screen.getByRole("button", { name: /Save settings/ }));
    await waitFor(() => expect(patch).toEqual({ alert_cooldown_seconds: 120 }));
  });

  it("blocks saving when the risk weights don't add up to 1", async () => {
    signIn(makeUser({ role: "admin" }));
    mockFetch((url) => (url.includes("/models") ? [200, models] : url.includes("/feedback") ? [200, feedback] : [200, settings]));
    renderPage(<SettingsPage />, "/settings");
    const hazard = await screen.findByLabelText("Hazard");
    await userEvent.clear(hazard);
    await userEvent.type(hazard, "0.5");
    expect(screen.getByText(/They add up to 1\.15/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Save settings/ })).toBeDisabled();
  });

  it("rejects more sightings than frames in the window", async () => {
    signIn(makeUser({ role: "admin" }));
    mockFetch((url) => (url.includes("/models") ? [200, models] : url.includes("/feedback") ? [200, feedback] : [200, settings]));
    renderPage(<SettingsPage />, "/settings");
    const hits = await screen.findByLabelText("Sightings needed");
    await userEvent.clear(hits);
    await userEvent.type(hits, "12");
    expect(screen.getByText("Can't be more than the frames in the window.")).toBeInTheDocument();
  });

  it("is read-only for officers and never asks for the model list", async () => {
    signIn(makeUser({ role: "officer", name: "Owen Officer" }));
    const fetch = mockFetch(() => [200, settings]);
    renderPage(<SettingsPage />, "/settings");
    expect(await screen.findByText(/Only admins can change these/)).toBeInTheDocument();
    expect(screen.getByLabelText("Cooldown (seconds)")).toBeDisabled();
    expect(screen.queryByRole("button", { name: /Save settings/ })).not.toBeInTheDocument();
    expect(fetch.mock.calls.some(([u]) => String(u).includes("/models"))).toBe(false);
    // Their own notifications are still editable.
    expect(screen.getByRole("button", { name: /Save notifications/ })).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Email me about critical alerts"));
    expect(screen.getByRole("button", { name: /Save notifications/ })).toBeEnabled();
  });

  it("shows an error with a retry when settings fail to load", async () => {
    signIn();
    mockFetch((url) =>
      url.includes("/feedback") ? [200, feedback] : [500, { error: { code: "internal", message: "Database is down" } }],
    );
    renderPage(<SettingsPage />, "/settings");
    expect(await screen.findByText("We couldn't load the settings")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
  });
});

const logs: AuditLog[] = [
  {
    id: "a1",
    ts: "2026-12-06T10:00:00Z",
    actor_id: "u1",
    actor_email: "asha@example.com",
    action: "settings.update",
    entity_type: "settings",
    entity_id: "runtime",
    changes: { alert_cooldown_seconds: { from: 60, to: 120 } },
    ip: "10.0.0.5",
  },
  {
    id: "a2",
    ts: "2026-12-06T09:00:00Z",
    actor_id: "u1",
    actor_email: "asha@example.com",
    action: "auth.login",
    entity_type: "user",
    entity_id: "u1",
    changes: null,
    ip: null,
  },
];

describe("Audit log page", () => {
  it("lists entries in plain English and expands the changes", async () => {
    signIn();
    mockFetch((url) => (url.includes("/actions") ? [200, ["auth.login", "settings.update"]] : [200, { items: logs, total: 2, page: 1, page_size: 25 }]));
    renderPage(<AuditLogPage />, "/audit");
    expect(await screen.findByText("Changed settings")).toBeInTheDocument();
    expect(screen.getByText("Signed in")).toBeInTheDocument();
    const details = screen.getAllByRole("button", { name: /Details/ });
    expect(details).toHaveLength(1); // the sign-in has no changes to show
    await userEvent.click(details[0]);
    expect(screen.getByText("alert_cooldown_seconds")).toBeInTheDocument();
    expect(screen.getByText("60 → 120")).toBeInTheDocument();
    expect(screen.getByText("10.0.0.5")).toBeInTheDocument();
  });

  it("sends the search and time range, and offers to clear filters when nothing matches", async () => {
    signIn();
    const fetch = mockFetch((url) => (url.includes("/actions") ? [200, []] : [200, { items: [], total: 0, page: 1, page_size: 25 }]));
    renderPage(<AuditLogPage />, "/audit");
    expect(await screen.findByText("Nothing matches these filters")).toBeInTheDocument();
    const first = fetch.mock.calls.map(([u]) => String(u)).find((u) => u.includes("/audit-logs?"));
    expect(first).toContain("since=");
    await userEvent.type(screen.getByLabelText("Search the audit log"), "owen");
    await waitFor(() => expect(fetch.mock.calls.some(([u]) => String(u).includes("q=owen"))).toBe(true));
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await screen.findByText("No activity yet")).toBeInTheDocument();
  });
});

describe("Landing page", () => {
  it("invites visitors to sign in and shows measured results", () => {
    signOut();
    useAuthStore.setState({ status: "anonymous" });
    renderPage(<LandingPage />, "/");
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Sign in/ })[0]).toHaveAttribute("href", "/login");
    expect(screen.getByText("87 ms")).toBeInTheDocument();
    expect(screen.getByText("0.77")).toBeInTheDocument();
  });

  it("sends signed-in users to the dashboard", () => {
    signIn();
    renderPage(<LandingPage />, "/");
    expect(screen.getAllByRole("link", { name: /Open dashboard/ })[0]).toHaveAttribute("href", "/dashboard");
  });
});

const shellRoutes = [{ element: <AppShell />, children: [{ path: "/dashboard", element: <p>Dashboard content</p> }] }];

describe("Onboarding tour", () => {
  it("runs for new users and saves completion when skipped", async () => {
    signIn(makeUser({ tour_completed: false }));
    let body: unknown = null;
    mockFetch((url, init) => {
      if (url.endsWith("/auth/me") && init?.method === "PATCH") {
        body = JSON.parse(String(init.body));
        return [200, makeUser({ tour_completed: true })];
      }
      return [200, []];
    });
    renderRoutes(shellRoutes, "/dashboard");
    const dialog = await screen.findByRole("dialog", { name: "Welcome to SafeVision" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Next" }));
    expect(screen.getByRole("dialog", { name: "Dashboard" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Skip tour" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => expect(body).toEqual({ tour_completed: true }));
  });

  it("skips admin-only steps for officers and can be restarted from the account menu", async () => {
    signIn(makeUser({ role: "officer", name: "Owen Officer", tour_completed: true }));
    mockFetch(() => [200, []]);
    renderRoutes(shellRoutes, "/dashboard");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Account menu/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: /Restart tour/ }));
    expect(await screen.findByText("Step 1 of 7")).toBeInTheDocument();
  });
});

const job: VideoJob = {
  id: "j1",
  title: "Dock shift",
  filename: "dock.mp4",
  size: 4_000_000,
  status: "done",
  progress: 100,
  required_ppe: ["helmet", "vest"],
  sample_fps: 5,
  duration_s: 42,
  native_fps: 25,
  frames_total: 1050,
  frames_done: 210,
  findings_count: 1,
  by_violation: { no_helmet: 1 },
  by_severity: { high: 1 },
  processing_s: 12,
  speed: 3.5,
  model: "ppe-yolov8n.pt",
  error: null,
  cancel_requested: false,
  created_by_name: "Asha Admin",
  created_at: "2026-12-06T10:00:00Z",
  started_at: "2026-12-06T10:00:01Z",
  finished_at: "2026-12-06T10:00:13Z",
};

const finding: VideoFinding = {
  id: "f1",
  rule: "missing_ppe",
  rule_label: "Missing PPE",
  violation: "no_helmet",
  title: "No helmet",
  t_start: 4,
  t_alert: 6,
  t_end: 11.5,
  confidence: 0.82,
  risk_score: 71,
  severity: "high",
  risk: { score: 71, severity: "high", factors: [] },
  rule_trace: ["No helmet seen in 6 of the last 10 frames"],
  sightings: 9,
  bbox: [0.1, 0.1, 0.3, 0.6],
};

describe("Video analysis", () => {
  it("shows an empty list and checks the upload before sending", async () => {
    signIn();
    const fetch = mockFetch(() => [200, []]);
    renderPage(<VideoAnalysisPage />, "/video");
    expect(await screen.findByText("No videos analysed yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Upload and analyse/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose a video to upload.");
    const bad = new File(["x"], "notes.txt", { type: "text/plain" });
    await userEvent.upload(screen.getByLabelText("Video file"), bad, { applyAccept: false });
    expect(screen.getByRole("alert")).toHaveTextContent("Choose an MP4, MOV, AVI, MKV or WebM file.");
    expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });

  it("shows progress while a job runs", async () => {
    signIn();
    mockFetch(() => [200, { ...job, status: "running", progress: 40, frames_done: 84, findings_count: 0 }]);
    renderRoutes([{ path: "/video/:jobId", element: <VideoJobPage /> }], "/video/j1");
    expect(await screen.findByText("Analysing: 40%")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Analysis progress" })).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByRole("button", { name: /Stop/ })).toBeInTheDocument();
  });

  it("lists findings and explains the selected one", async () => {
    signIn();
    mockFetch((url) => {
      if (url.includes("/findings")) return [200, [finding]];
      if (url.includes("/timeline")) return [200, { step_s: 1, points: [{ t: 5, people: 1, violations: { no_helmet: 3 } }] }];
      return [200, job];
    });
    renderRoutes([{ path: "/video/:jobId", element: <VideoJobPage /> }], "/video/j1");
    const item = await screen.findByRole("button", { name: /No helmet/ });
    expect(item).toHaveTextContent("00:04 to 00:11");
    await userEvent.click(item);
    expect(screen.getByText("No helmet seen in 6 of the last 10 frames")).toBeInTheDocument();
  });

  it("explains a failed job", async () => {
    signIn();
    mockFetch(() => [200, { ...job, status: "failed", error: "Couldn't read any frames from the video." }]);
    renderRoutes([{ path: "/video/:jobId", element: <VideoJobPage /> }], "/video/j1");
    expect(await screen.findByText("The analysis failed")).toBeInTheDocument();
    expect(screen.getByText("Couldn't read any frames from the video.")).toBeInTheDocument();
  });
});
