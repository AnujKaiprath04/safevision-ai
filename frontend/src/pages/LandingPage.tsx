import { ArrowRight, Bell, Bot, Eye, Film, HardHat, LineChart, ShieldCheck } from "lucide-react";
import { Link } from "react-router";

import { Logo } from "@/components/layout/Logo";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/stores/auth";

/**
 * Public landing page. The numbers are measured results from this project
 * (docs/phase-2b.md and docs/phase-3.md), not marketing figures.
 */
const RESULTS = [
  { value: "0.77", label: "mAP50 on our PPE validation set", note: "YOLOv8n, 12 classes, CPU-trained" },
  { value: "87 ms", label: "median time from frame to alert", note: "p95 177 ms over 84 alerts" },
  { value: "1.76×", label: "heatmap focus on the flagged person", note: "EigenCAM attention lift, 40 alerts" },
];

const FEATURES = [
  { icon: HardHat, title: "PPE and zone rules", body: "Spots missing helmets, vests and masks inside the zones you draw, and confirms over several frames before alerting." },
  { icon: Bell, title: "Live alerts with a reason", body: "Each alert comes with a snapshot, a risk score broken into its factors, and a heatmap of what the model looked at." },
  { icon: LineChart, title: "Compliance analytics", body: "Trends by zone, camera and shift, so you can see where things are slipping before an accident does it for you." },
  { icon: Bot, title: "Safety Copilot", body: "Ask about alerts and your SOPs in plain English. Every answer cites the alert or document it came from." },
  { icon: Film, title: "Recorded video checks", body: "Upload a clip and get a timeline of every PPE problem in it, with a jump-to-moment for each finding." },
  { icon: Eye, title: "Audit trail", body: "Every sign-in and change is logged with who did it and when, and the log can't be edited." },
];

export function LandingPage() {
  const status = useAuthStore((s) => s.status);
  const signedIn = status === "authenticated";
  const cta = signedIn ? { to: "/dashboard", label: "Open dashboard" } : { to: "/login", label: "Sign in" };

  return (
    <div className="min-h-svh bg-background text-foreground">
      <a
        href="#content"
        className="sr-only z-50 rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <header className="border-b">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Button asChild size="sm">
              <Link to={cta.to}>{cta.label}</Link>
            </Button>
          </div>
        </div>
      </header>

      <main id="content">
        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
          <div className="max-w-3xl space-y-6">
            <p className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs text-muted-foreground">
              <ShieldCheck className="size-3.5" aria-hidden="true" /> Final-year project · computer vision for site safety
            </p>
            <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
              See PPE problems as they happen, and understand why they were flagged.
            </h1>
            <p className="text-lg text-muted-foreground">
              SafeVision watches your existing cameras for missing protective equipment in the zones that need it, sends an alert
              with the evidence, and helps you spot patterns across shifts and sites.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button asChild size="lg">
                <Link to={cta.to}>
                  {cta.label} <ArrowRight />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <a href="#results">See the results</a>
              </Button>
            </div>
          </div>
        </section>

        <section id="results" aria-labelledby="results-heading" className="border-y bg-muted/40">
          <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
            <h2 id="results-heading" className="mb-6 text-sm font-medium tracking-wide text-muted-foreground uppercase">
              Measured results
            </h2>
            <ul className="grid gap-6 sm:grid-cols-3">
              {RESULTS.map((r) => (
                <li key={r.label} className="space-y-1">
                  <p className="text-4xl font-semibold tabular-nums">{r.value}</p>
                  <p className="font-medium">{r.label}</p>
                  <p className="text-sm text-muted-foreground">{r.note}</p>
                </li>
              ))}
            </ul>
            <p className="mt-6 text-xs text-muted-foreground">
              Measured on this project's own validation split and demo footage. Real-site accuracy depends on camera angle,
              lighting and distance.
            </p>
          </div>
        </section>

        <section aria-labelledby="features-heading" className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 id="features-heading" className="mb-8 text-2xl font-semibold tracking-tight">
            What it does
          </h2>
          <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <li key={f.title} className="space-y-2 rounded-lg border p-5">
                <span className="flex size-9 items-center justify-center rounded-md bg-accent text-accent-foreground">
                  <f.icon className="size-5" aria-hidden="true" />
                </span>
                <h3 className="font-medium">{f.title}</h3>
                <p className="text-sm text-muted-foreground">{f.body}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-6 text-sm text-muted-foreground sm:px-6">
          <span>SafeVision AI · B.Tech final-year project</span>
          <Link to={cta.to} className="underline-offset-4 hover:underline">
            {cta.label}
          </Link>
        </div>
      </footer>
    </div>
  );
}
