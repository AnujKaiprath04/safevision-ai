import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useUpdateMe } from "@/hooks/useSettings";
import type { Role } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";
import { useTourStore } from "@/stores/tour";

interface Step {
  /** `data-tour` value to point at. Steps without one (or whose target is hidden) show as a centred card. */
  target?: string;
  title: string;
  body: string;
  roles?: Role[];
}

const STEPS: Step[] = [
  {
    title: "Welcome to SafeVision",
    body: "A quick tour of where things are. It takes about 30 seconds, and you can skip it at any time.",
  },
  { target: "nav-dashboard", title: "Dashboard", body: "Today at a glance: open alerts, the riskiest zones and what changed since yesterday." },
  { target: "nav-live", title: "Live monitoring", body: "Watch camera feeds with the PPE boxes drawn on top." },
  { target: "nav-incidents", title: "Alerts", body: "Every alert, with the snapshot and why it was flagged. Acknowledge or resolve them here." },
  { target: "nav-analytics", title: "Analytics", body: "Compliance trends by zone, camera and shift.", roles: ["admin", "manager"] },
  { target: "nav-copilot", title: "Safety Copilot", body: "Ask questions about alerts and your safety documents in plain English. Answers cite their sources." },
  { target: "nav-video", title: "Video analysis", body: "Upload a recorded clip and get a timeline of every PPE problem in it." },
  { target: "nav-cameras", title: "Cameras and zones", body: "Add cameras and draw the zones where PPE is required.", roles: ["admin"] },
  { target: "nav-settings", title: "Settings", body: "Choose which alerts notify you. You can restart this tour from your account menu." },
];

function findTarget(name: string | undefined): HTMLElement | null {
  if (!name) return null;
  const els = Array.from(document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`));
  return els.find((el) => el.getClientRects().length > 0) ?? null;
}

/** First-run walkthrough of the sidebar. Finishing or skipping saves `tour_completed` on the account. */
export function OnboardingTour() {
  const user = useAuthStore((s) => s.user);
  const { restarted, dismissed } = useTourStore();
  const open = !!user && !dismissed && (restarted || !user.tour_completed);
  // Mounting fresh each time it opens starts it from step 1.
  return open ? <Tour /> : null;
}

function Tour() {
  const user = useAuthStore((s) => s.user);
  const dismiss = useTourStore((s) => s.dismiss);
  const updateMe = useUpdateMe();
  const steps = useMemo(() => STEPS.filter((s) => !s.roles || (user && s.roles.includes(user.role))), [user]);
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const step = steps[Math.min(index, steps.length - 1)];
  const last = index >= steps.length - 1;

  const measure = useCallback(() => {
    const el = findTarget(step?.target);
    if (el) el.scrollIntoView({ block: "nearest" });
    setRect(el ? el.getBoundingClientRect() : null);
  }, [step?.target]);

  useEffect(() => {
    const frame = requestAnimationFrame(measure);
    window.addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", measure);
    };
  }, [measure]);

  const finish = useCallback(() => {
    dismiss();
    if (user && !user.tour_completed) updateMe.mutate({ tour_completed: true });
  }, [dismiss, updateMe, user]);

  useEffect(() => {
    cardRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finish, index]);

  if (!step) return null;

  const pad = 6;
  const cardStyle: React.CSSProperties = rect
    ? {
        top: Math.max(12, Math.min(rect.top - 8, window.innerHeight - 220)),
        left: Math.min(rect.right + 16, window.innerWidth - 336),
      }
    : { top: "50%", left: "50%", transform: "translate(-50%, -50%)" };

  return (
    <div className="fixed inset-0 z-[60]" data-testid="onboarding-tour">
      {rect ? (
        // A ring around the target with a dimmed page behind it (the huge shadow does the dimming).
        <div
          aria-hidden="true"
          className="pointer-events-none fixed rounded-md ring-2 ring-primary transition-all duration-200"
          style={{
            top: rect.top - pad,
            left: rect.left - pad,
            width: rect.width + pad * 2,
            height: rect.height + pad * 2,
            boxShadow: "0 0 0 9999px rgb(0 0 0 / 0.5)",
          }}
        />
      ) : (
        <div aria-hidden="true" className="fixed inset-0 bg-black/50" />
      )}
      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        aria-describedby="tour-body"
        tabIndex={-1}
        className="fixed w-80 max-w-[calc(100vw-24px)] space-y-3 rounded-2xl border bg-popover p-4 text-popover-foreground shadow-2xl backdrop-blur-xl outline-none"
        style={cardStyle}
      >
        <p className="text-xs text-muted-foreground">
          Step {index + 1} of {steps.length}
        </p>
        <h2 id="tour-title" className="text-base font-semibold">
          {step.title}
        </h2>
        <p id="tour-body" className="text-sm text-muted-foreground">
          {step.body}
        </p>
        <div className="flex items-center justify-between gap-2 pt-1">
          <Button variant="ghost" size="sm" onClick={finish}>
            Skip tour
          </Button>
          <div className="flex gap-2">
            {index > 0 && (
              <Button variant="outline" size="sm" onClick={() => setIndex(index - 1)}>
                Back
              </Button>
            )}
            <Button size="sm" onClick={() => (last ? finish() : setIndex(index + 1))}>
              {last ? "Done" : "Next"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
