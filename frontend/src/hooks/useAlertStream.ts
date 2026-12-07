import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { API_BASE } from "@/lib/api";
import { playAlertTone } from "@/lib/sound";
import { SEVERITY_LABELS, type IncidentEvent } from "@/lib/types";
import { useAlertsStore } from "@/stores/alerts";
import { useAuthStore } from "@/stores/auth";

/** ws(s)://host/api/v1/ws, or an absolute VITE_API_URL turned into ws(s). */
export function socketUrl(token: string): string {
  const base = API_BASE.startsWith("http")
    ? API_BASE.replace(/^http/, "ws")
    : `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}${API_BASE}`;
  return `${base}/ws?token=${encodeURIComponent(token)}`;
}

export function backoffMs(attempt: number): number {
  return Math.min(30_000, 1000 * 2 ** Math.max(0, attempt - 1));
}

/**
 * Keeps one WebSocket open while signed in. New incidents raise a toast (with a
 * "View" button, so it is 2 clicks to the incident), optionally beep, and refresh
 * every incidents query. Reconnects with backoff 1 s, 2 s, 4 s ... 30 s.
 */
export function useAlertStream() {
  const token = useAuthStore((s) => s.accessToken);
  const qc = useQueryClient();
  const navigate = useNavigate();

  useEffect(() => {
    if (!token) return;
    let ws: WebSocket | null = null;
    let attempt = 0;
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;
    const { setSocket } = useAlertsStore.getState();

    const onEvent = (ev: IncidentEvent) => {
      qc.invalidateQueries({ queryKey: ["incidents"] });
      const inc = ev.incident;
      const store = useAlertsStore.getState();
      if (ev.type === "incident.updated") {
        store.update(inc);
        return;
      }
      store.push({ ...inc, receivedAt: new Date().toISOString() });
      if (store.soundOn) playAlertTone(inc.severity);
      const where = [inc.camera_name, inc.zone_name].filter(Boolean).join(" · ");
      toast(`${SEVERITY_LABELS[inc.severity]}: ${inc.title}`, {
        id: inc.id,
        description: `${where} · risk ${inc.risk_score}`,
        duration: inc.severity === "critical" || inc.severity === "high" ? 15_000 : 8_000,
        action: { label: "View", onClick: () => navigate(`/incidents/${inc.id}`) },
      });
    };

    const connect = () => {
      // Always use the newest token (it rotates every 15 minutes).
      const current = useAuthStore.getState().accessToken;
      if (!current || closed) return;
      setSocket("connecting");
      ws = new WebSocket(socketUrl(current));
      ws.onopen = () => {
        attempt = 0;
        setSocket("live");
        ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25_000);
      };
      ws.onmessage = (msg) => {
        try {
          const data = JSON.parse(msg.data as string);
          if (data.type === "incident.created" || data.type === "incident.updated") onEvent(data as IncidentEvent);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        clearInterval(ping);
        if (closed) return;
        setSocket("offline");
        attempt += 1;
        retry = setTimeout(connect, backoffMs(attempt));
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      clearInterval(ping);
      ws?.close();
    };
    // Reconnect only when signing in or out, not on every token rotation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [!!token]);
}
