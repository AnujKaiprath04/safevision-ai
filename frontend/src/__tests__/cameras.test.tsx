import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { CamerasPage } from "@/pages/CamerasPage";
import { LivePage } from "@/pages/LivePage";
import { ZoneEditorPage } from "@/pages/ZoneEditorPage";
import type { Camera } from "@/lib/types";
import { useAlertsStore } from "@/stores/alerts";
import { useUiStore } from "@/stores/ui";
import { makeUser, mockFetch, renderPage, renderRoutes, signIn } from "@/test/utils";

const cam = (over: Partial<Camera> = {}): Camera => ({
  id: "c1",
  name: "Gate 1",
  location: "North entrance",
  source_type: "rtsp",
  source_display: "rtsp://***@10.0.0.5/s1",
  fps_target: 5,
  enabled: true,
  is_demo: false,
  zone_count: 0,
  status: { state: "online", fps: 4.8, last_frame_at: null, message: null, model: "ppe-yolo26n", people: 3 },
  created_at: "2026-12-06T00:00:00Z",
  updated_at: "2026-12-06T00:00:00Z",
  ...over,
});

describe("CamerasPage", () => {
  beforeEach(() => signIn());

  it("shows cameras with status as icon + text", async () => {
    mockFetch(() => [200, [cam(), cam({ id: "c2", name: "Demo camera", is_demo: true, status: { ...cam().status, state: "reconnecting", message: "Stream dropped" } })]]);
    renderPage(<CamerasPage />);
    expect(await screen.findByText("Gate 1")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Reconnecting")).toBeInTheDocument();
    expect(screen.getByText("Demo")).toBeInTheDocument();
    expect(screen.getByText("Stream dropped")).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    mockFetch(() => [200, []]);
    renderPage(<CamerasPage />);
    expect(await screen.findByText("No cameras yet")).toBeInTheDocument();
  });

  it("validates the add-camera form before calling the API", async () => {
    const spy = mockFetch(() => [200, []]);
    renderPage(<CamerasPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Add camera" }))[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("RTSP address"), "http://wrong");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add camera" }));
    expect(within(dialog).getByText("Enter a name")).toBeInTheDocument();
    expect(within(dialog).getByText("Must start with rtsp://")).toBeInTheDocument();
    expect(spy.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(0);
  });

  it("asks before deleting", async () => {
    const spy = mockFetch((_url, init) => (init?.method === "DELETE" ? [204, null] : [200, [cam()]]));
    renderPage(<CamerasPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Actions for Gate 1" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: /Delete/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Delete Gate 1?")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete camera" }));
    expect(spy.mock.calls.some(([url, init]) => String(url).endsWith("/cameras/c1") && init?.method === "DELETE")).toBe(true);
  });
});

describe("LivePage", () => {
  it("shows enabled cameras and counts the ones turned off", async () => {
    signIn(makeUser({ role: "officer" }));
    mockFetch(() => [200, [cam(), cam({ id: "c2", name: "Yard", enabled: false, status: { ...cam().status, state: "disabled" } })]]);
    renderPage(<LivePage />);
    expect(await screen.findByText("Gate 1")).toBeInTheDocument();
    expect(screen.queryByText("Yard")).not.toBeInTheDocument();
    expect(screen.getByText("1 camera is turned off and not shown.")).toBeInTheDocument();
    expect(screen.getByAltText("Live view from Gate 1").getAttribute("src")).toContain("/cameras/c1/stream?token=test-token");
    expect(screen.queryByRole("link", { name: "Manage cameras" })).not.toBeInTheDocument();
  });

  it("shows an offline message instead of a broken image", async () => {
    signIn();
    mockFetch(() => [200, [cam({ status: { ...cam().status, state: "offline", message: "Vision worker has not reported yet" } })]]);
    renderPage(<LivePage />);
    expect(await screen.findByText("Vision worker has not reported yet")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});

describe("Camera grid", () => {
  beforeEach(() => {
    signIn();
    useUiStore.setState({ wallLayout: "auto" });
    useAlertsStore.setState({ recent: [], unread: 0, soundOn: false });
  });

  it("switches layout and remembers it", async () => {
    mockFetch(() => [200, [cam(), cam({ id: "c2", name: "Yard" }), cam({ id: "c3", name: "Dock" })]]);
    renderPage(<LivePage />);
    expect(await screen.findByText("3 cameras live")).toBeInTheDocument();
    const group = screen.getByRole("radiogroup", { name: "Grid layout" });
    expect(within(group).getByRole("radio", { name: "Auto" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(within(group).getByRole("radio", { name: "3×3" }));
    expect(within(group).getByRole("radio", { name: "3×3" })).toHaveAttribute("aria-checked", "true");
    expect(useUiStore.getState().wallLayout).toBe("3");
    expect(screen.getByRole("list").className).toContain("lg:grid-cols-3");
  });

  it("flags a camera that just raised an alert, with text not only colour", async () => {
    const alert = {
      id: "i1", camera_id: "c2", camera_name: "Yard", zone_name: "Work area", rule: "missing_ppe", violation: "no_helmet",
      title: "No helmet", severity: "high", risk_score: 70, status: "open", detected_at: new Date().toISOString(),
      has_heatmap: false,
    } as const;
    useAlertsStore.setState({
      recent: [
        { ...alert, receivedAt: new Date().toISOString() },
        { ...alert, id: "old", camera_id: "c1", title: "No vest", receivedAt: new Date(Date.now() - 120_000).toISOString() },
      ],
    });
    mockFetch(() => [200, [cam(), cam({ id: "c2", name: "Yard" })]]);
    renderPage(<LivePage />);
    expect(await screen.findByText("New alert: No helmet")).toBeInTheDocument();
    expect(screen.queryByText("New alert: No vest")).not.toBeInTheDocument(); // older than 30 s
  });
});

describe("ZoneEditorPage", () => {
  it("draws a zone by clicking and saves normalised points", async () => {
    signIn();
    const spy = mockFetch((url, init) => {
      if (init?.method === "POST") return [201, { id: "z1" }];
      if (String(url).includes("/zones")) return [200, []];
      return [200, cam()];
    });
    renderRoutes([{ path: "/cameras/:cameraId/zones", element: <ZoneEditorPage /> }], "/cameras/c1/zones");
    const area = await screen.findByRole("application");
    fireEvent.load(area.querySelector("img")!);
    area.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 500 }) as DOMRect;

    // Saving with no points explains what to do.
    await userEvent.type(screen.getByLabelText("Zone name"), "Loading bay");
    await userEvent.click(screen.getByRole("button", { name: "Save zone" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 3 points");

    for (const [x, y] of [[100, 100], [600, 100], [600, 400]]) fireEvent.click(area, { clientX: x, clientY: y });
    expect(screen.getByText("3 points placed")).toBeInTheDocument();
    fireEvent.keyDown(area, { key: "Backspace" });
    expect(screen.getByText("2 points placed")).toBeInTheDocument();
    fireEvent.click(area, { clientX: 100, clientY: 400 });

    await userEvent.click(screen.getByRole("button", { name: "Save zone" }));
    const post = spy.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(String(post[0])).toContain("/cameras/c1/zones");
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({
      name: "Loading bay",
      polygon: [[0.1, 0.2], [0.6, 0.2], [0.1, 0.8]],
      zone_type: "ppe_required",
      criticality: 3,
      required_ppe: ["helmet", "vest"],
    });
  });
});
