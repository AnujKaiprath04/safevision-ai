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
  { icon: HardHat, title: "PPE and zone rules", body: "Spots missing helmets, vests, goggles and gloves inside the zones you draw, and confirms over several frames before alerting." },
  { icon: Bell, title: "Live alerts with a reason", body: "Each alert comes with a snapshot, a risk score broken into its factors, and a heatmap of what the model looked at." },
  { icon: LineChart, title: "Compliance analytics", body: "Trends by zone, camera and shift, so you can see where things are slipping before an accident does it for you." },
  { icon: Bot, title: "Safety Copilot", body: "Ask about alerts and your SOPs in plain English. Every answer cites the alert or document it came from." },
  { icon: Film, title: "Recorded video checks", body: "Upload a clip and get a timeline of every PPE problem in it, with a jump-to-moment for each finding." },
  { icon: Eye, title: "Audit trail", body: "Every sign-in and change is logged with who did it and when, and the log can't be edited." },
];

/** Decorative preview of what an alert looks like. Clearly labelled as an example, not live data. */
function ExampleAlert() {
  return (
    <div aria-hidden="true" className="relative mx-auto hidden w-full max-w-sm lg:block">
      <div className="bg-accent-gradient absolute -inset-6 -z-10 rounded-[2.5rem] opacity-25 blur-3xl" />
      <div className="glass rotate-1 space-y-4 rounded-3xl border border-white/60 p-6 transition-transform duration-500 hover:rotate-0 dark:border-white/10">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Example alert</span>
          <span className="inline-flex items-center gap-1 rounded-full border border-sev-high/40 bg-sev-high/12 px-2.5 py-0.5 text-xs font-medium">
            <HardHat className="size-3 text-sev-high" /> High · 72
          </span>
        </div>
        <div>
          <p className="text-lg font-semibold">No helmet</p>
          <p className="text-sm text-muted-foreground">Scaffold zone · camera 2</p>
        </div>
        <div className="space-y-2 rounded-2xl bg-white/50 p-4 text-sm dark:bg-white/5">
          <p className="font-medium">Why it fired</p>
          <p className="text-muted-foreground">Helmet missing in 8 of the last 10 frames, inside a PPE-required zone.</p>
          <div className="h-2 overflow-hidden rounded-full bg-muted">
            <div className="bg-accent-gradient h-full w-[72%] rounded-full" />
          </div>
        </div>
        <div className="flex gap-2">
          <span className="bg-accent-gradient flex-1 rounded-xl py-2 text-center text-sm font-medium text-primary-foreground">Acknowledge</span>
          <span className="flex-1 rounded-xl border border-white/70 bg-white/55 py-2 text-center text-sm font-medium dark:border-white/10 dark:bg-white/5">
            False alarm
          </span>
        </div>
      </div>
    </div>
  );
}

export function LandingPage() {
  const status = useAuthStore((s) => s.status);
  const signedIn = status === "authenticated";
  const cta = signedIn ? { to: "/dashboard", label: "Open dashboard" } : { to: "/login", label: "Sign in" };

  return (
    <div className="min-h-svh text-foreground">
      <a
        href="#content"
        className="sr-only z-50 rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
        <div className="glass mx-auto flex h-14 max-w-6xl items-center justify-between rounded-2xl border border-white/60 px-4 dark:border-white/10">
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
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-24 lg:grid-cols-[1.2fr_1fr]">
          <div className="animate-page-in space-y-6">
            <p className="glass inline-flex items-center gap-2 rounded-full border border-white/60 px-3 py-1 text-xs text-muted-foreground dark:border-white/10">
              <ShieldCheck className="size-3.5" aria-hidden="true" /> Final-year project · computer vision for site safety
            </p>
            <h1 className="text-4xl font-bold tracking-tight sm:text-6xl sm:leading-[1.05]">
              See PPE problems <span className="text-accent-gradient">as they happen</span>, and understand why they were
              flagged.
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
          <ExampleAlert />
        </section>

        <section id="results" aria-labelledby="results-heading" className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="glass rounded-3xl border border-white/60 p-8 dark:border-white/10 sm:p-10">
            <h2 id="results-heading" className="mb-6 text-sm font-medium tracking-wide text-muted-foreground uppercase">
              Measured results
            </h2>
            <ul className="grid gap-6 sm:grid-cols-3">
              {RESULTS.map((r) => (
                <li key={r.label} className="space-y-1">
                  <p className="text-accent-gradient text-5xl font-bold tracking-tight tabular-nums">{r.value}</p>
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
              <li
                key={f.title}
                className="glass group space-y-2 rounded-2xl border border-white/60 p-6 transition-transform duration-300 hover:-translate-y-1 dark:border-white/10"
              >
                <span className="bg-accent-gradient flex size-10 items-center justify-center rounded-xl text-primary-foreground shadow-md shadow-primary/25 transition-transform duration-300 group-hover:scale-110">
                  <f.icon className="size-5" aria-hidden="true" />
                </span>
                <h3 className="font-medium">{f.title}</h3>
                <p className="text-sm text-muted-foreground">{f.body}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="mt-8 border-t border-border">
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
