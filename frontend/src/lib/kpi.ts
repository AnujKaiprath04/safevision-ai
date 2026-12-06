import type { Kpis } from "@/lib/types";

export function complianceDelta(k: Kpis, prevLabel: string): { text: string; better: boolean | null } | null {
  if (k.compliance === null || k.compliance_previous === null) return null;
  const pts = (k.compliance - k.compliance_previous) * 100;
  if (Math.abs(pts) < 0.05) return { text: `Same as ${prevLabel}`, better: null };
  return { text: `${pts > 0 ? "+" : "−"}${Math.abs(pts).toFixed(1)} pts vs ${prevLabel}`, better: pts > 0 };
}

export function incidentsDelta(k: Kpis, prevLabel: string): { text: string; better: boolean | null } | null {
  if (!k.incidents_previous) return k.incidents ? { text: `None in ${prevLabel}`, better: null } : null;
  const pct = ((k.incidents - k.incidents_previous) / k.incidents_previous) * 100;
  if (Math.abs(pct) < 0.5) return { text: `Same as ${prevLabel}`, better: null };
  return { text: `${pct > 0 ? "+" : "−"}${Math.abs(pct).toFixed(0)}% vs ${prevLabel}`, better: pct < 0 };
}
