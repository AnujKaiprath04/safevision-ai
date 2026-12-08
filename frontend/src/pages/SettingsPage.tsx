import { Bell, Check, Cpu, Download, GraduationCap, Lock, RotateCcw, Save, SlidersHorizontal } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  feedbackExportUrl,
  useFeedbackStats,
  useModels,
  useRuntimeSettings,
  useUpdateMe,
  useUpdateSettings,
} from "@/hooks/useSettings";
import { formatDateTime } from "@/lib/format";
import {
  type ModelFile,
  type NotificationPrefs,
  type RiskWeightKey,
  type RuntimeSettings,
  type RuntimeSettingsValues,
  SEVERITY_LABELS,
} from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

import { FormField } from "./FormField";

const WEIGHT_LABELS: Record<RiskWeightKey, { label: string; hint: string }> = {
  hazard: { label: "Hazard", hint: "How dangerous the missing item is" },
  zone: { label: "Zone", hint: "How risky the zone is" },
  repeat: { label: "Repeat", hint: "Same person or camera again recently" },
  confidence: { label: "Confidence", hint: "How sure the model is" },
  persistence: { label: "Persistence", hint: "How long it lasted" },
};
const WEIGHT_KEYS = Object.keys(WEIGHT_LABELS) as RiskWeightKey[];

type Draft = RuntimeSettingsValues;

function sameValues(a: Draft, b: Draft) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function pick(s: Draft): Draft {
  return {
    detect_confidence: s.detect_confidence,
    alert_min_confidence: s.alert_min_confidence,
    rule_window_frames: s.rule_window_frames,
    rule_min_hits: s.rule_min_hits,
    alert_cooldown_seconds: s.alert_cooldown_seconds,
    near_miss_distance: s.near_miss_distance,
    near_miss_depth_check: s.near_miss_depth_check,
    enable_heatmaps: s.enable_heatmaps,
    active_model: s.active_model,
    risk_weights: { ...s.risk_weights },
  };
}

/** Only the fields that differ from the saved settings, so the audit log stays readable. */
function patchOf(saved: Draft, draft: Draft): Partial<Draft> {
  const out: Partial<Draft> = {};
  for (const k of Object.keys(draft) as (keyof Draft)[]) {
    if (JSON.stringify(saved[k]) !== JSON.stringify(draft[k])) {
      (out as Record<string, unknown>)[k] = draft[k];
    }
  }
  return out;
}

export function SettingsPage() {
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  return (
    <>
      <PageHeader title="Settings" description="Your notifications, and how detection and alerts behave." />
      <div className="space-y-6">
        <NotificationsCard />
        <DetectionSettings isAdmin={isAdmin} />
        {isAdmin && <FeedbackCard />}
      </div>
    </>
  );
}

function NotificationsCard() {
  const user = useAuthStore((s) => s.user);
  if (!user) return null;
  // Remount when the saved prefs change so the form starts from them.
  return <NotificationsForm key={JSON.stringify(user.notification_prefs)} saved={user.notification_prefs} />;
}

function NotificationsForm({ saved }: { saved: NotificationPrefs }) {
  const update = useUpdateMe();
  const [prefs, setPrefs] = useState<NotificationPrefs>(saved);
  const dirty = JSON.stringify(prefs) !== JSON.stringify(saved);

  const save = () =>
    update.mutate(
      { notification_prefs: prefs },
      { onSuccess: () => toast.success("Notification settings saved"), onError: (e) => toast.error(e.message) },
    );

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Bell className="size-4" aria-hidden="true" /> My notifications
        </CardTitle>
        <CardDescription>Only affects you. Saved to your account, so it follows you to any device.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <FormField id="min-severity" label="Notify me from" hint="Lower-severity alerts still appear in the Alerts list.">
            <Select
              value={prefs.min_severity}
              onValueChange={(v) => setPrefs({ ...prefs, min_severity: v as NotificationPrefs["min_severity"] })}
            >
              <SelectTrigger id="min-severity">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(["low", "medium", "high", "critical"] as const).map((s) => (
                  <SelectItem key={s} value={s}>
                    {SEVERITY_LABELS[s]} and above
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <label className="flex items-center gap-2 self-center text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={prefs.sound}
              onChange={(e) => setPrefs({ ...prefs, sound: e.target.checked })}
            />
            Play a sound for new alerts
          </label>
          <label className="flex items-center gap-2 self-center text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={prefs.email}
              onChange={(e) => setPrefs({ ...prefs, email: e.target.checked })}
            />
            Email me about critical alerts
          </label>
        </div>
        <div className="flex justify-end">
          <Button onClick={save} disabled={!dirty || update.isPending}>
            <Save /> {update.isPending ? "Saving…" : "Save notifications"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function NumberField({
  id,
  label,
  hint,
  value,
  onChange,
  min,
  max,
  step,
  disabled,
  defaultValue,
  error,
}: {
  id: string;
  label: string;
  hint: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
  step: number;
  disabled: boolean;
  defaultValue: number;
  error?: string;
}) {
  return (
    <FormField id={id} label={label} hint={`${hint} Default ${defaultValue}.`} error={error}>
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        min={min}
        max={max}
        step={step}
        value={Number.isFinite(value) ? value : ""}
        disabled={disabled}
        aria-invalid={!!error}
        aria-describedby={error ? `${id}-error` : `${id}-hint`}
        onChange={(e) => onChange(e.target.value === "" ? Number.NaN : Number(e.target.value))}
      />
    </FormField>
  );
}

function validate(d: Draft): Record<string, string> {
  const errs: Record<string, string> = {};
  const range = (k: keyof Draft, lo: number, hi: number) => {
    const v = d[k] as number;
    if (!Number.isFinite(v) || v < lo || v > hi) errs[k] = `Enter a number from ${lo} to ${hi}.`;
  };
  range("detect_confidence", 0.05, 0.95);
  range("alert_min_confidence", 0.05, 0.99);
  range("rule_window_frames", 1, 60);
  range("rule_min_hits", 1, 60);
  range("alert_cooldown_seconds", 0, 3600);
  range("near_miss_distance", 0, 5);
  if (!errs.rule_window_frames && !Number.isInteger(d.rule_window_frames)) errs.rule_window_frames = "Use a whole number.";
  if (!errs.rule_min_hits && !Number.isInteger(d.rule_min_hits)) errs.rule_min_hits = "Use a whole number.";
  if (!errs.rule_min_hits && !errs.rule_window_frames && d.rule_min_hits > d.rule_window_frames) {
    errs.rule_min_hits = "Can't be more than the frames in the window.";
  }
  const total = WEIGHT_KEYS.reduce((s, k) => s + (Number.isFinite(d.risk_weights[k]) ? d.risk_weights[k] : Number.NaN), 0);
  if (WEIGHT_KEYS.some((k) => !Number.isFinite(d.risk_weights[k]) || d.risk_weights[k] < 0 || d.risk_weights[k] > 1)) {
    errs.risk_weights = "Each weight must be between 0 and 1.";
  } else if (Math.abs(total - 1) > 0.001) {
    errs.risk_weights = `Weights must add up to 1. They add up to ${total.toFixed(2)}.`;
  }
  return errs;
}

function DetectionSettings({ isAdmin }: { isAdmin: boolean }) {
  const query = useRuntimeSettings();

  if (query.isLoading) {
    return (
      <Card>
        <CardContent className="space-y-4 pt-6" role="status" aria-label="Loading settings">
          <Skeleton className="h-6 w-48" />
          <div className="grid gap-4 sm:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }
  if (query.isError || !query.data) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} title="We couldn't load the settings" />;
  }
  // A new version (saved here or by another admin) remounts the form with the saved values.
  return <DetectionForm key={query.data.version} s={query.data} isAdmin={isAdmin} />;
}

function DetectionForm({ s, isAdmin }: { s: RuntimeSettings; isAdmin: boolean }) {
  const update = useUpdateSettings();
  const saved = useMemo(() => pick(s), [s]);
  const [draft, setDraft] = useState<Draft>(saved);
  const defaults = s.defaults;
  const errors = validate(draft);
  const dirty = !sameValues(saved, draft);
  const readOnly = !isAdmin;
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft({ ...draft, [k]: v });
  const weightTotal = WEIGHT_KEYS.reduce((sum, k) => sum + (Number.isFinite(draft.risk_weights[k]) ? draft.risk_weights[k] : 0), 0);

  const save = () => {
    if (Object.keys(errors).length) return;
    update.mutate(patchOf(saved, draft), {
      onSuccess: () => toast.success("Settings saved. Cameras pick them up within a few seconds."),
      onError: (e) => toast.error(e.message),
    });
  };

  return (
    <>
      {readOnly && (
        <Alert>
          <Lock className="size-4" aria-hidden="true" />
          <AlertDescription>Only admins can change these. You can see what the system is using right now.</AlertDescription>
        </Alert>
      )}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <SlidersHorizontal className="size-4" aria-hidden="true" /> Detection and alerts
          </CardTitle>
          <CardDescription>
            Applies to every camera and to new video checks.{" "}
            {s.updated_at ? `Last changed ${formatDateTime(s.updated_at)}${s.updated_by_name ? ` by ${s.updated_by_name}` : ""}.` : "Using the defaults from the server's .env file."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <NumberField
              id="detect-confidence"
              label="Detection confidence"
              hint="The model ignores boxes below this score."
              value={draft.detect_confidence}
              onChange={(v) => set("detect_confidence", v)}
              min={0.05}
              max={0.95}
              step={0.05}
              disabled={readOnly}
              defaultValue={defaults.detect_confidence}
              error={errors.detect_confidence}
            />
            <NumberField
              id="alert-confidence"
              label="Alert confidence"
              hint="A missing-PPE sighting counts only above this score."
              value={draft.alert_min_confidence}
              onChange={(v) => set("alert_min_confidence", v)}
              min={0.05}
              max={0.99}
              step={0.05}
              disabled={readOnly}
              defaultValue={defaults.alert_min_confidence}
              error={errors.alert_min_confidence}
            />
            <NumberField
              id="cooldown"
              label="Cooldown (seconds)"
              hint="Quiet time before the same alert fires again."
              value={draft.alert_cooldown_seconds}
              onChange={(v) => set("alert_cooldown_seconds", v)}
              min={0}
              max={3600}
              step={5}
              disabled={readOnly}
              defaultValue={defaults.alert_cooldown_seconds}
              error={errors.alert_cooldown_seconds}
            />
            <NumberField
              id="window"
              label="Frames in the window"
              hint="How many recent frames the rule looks at."
              value={draft.rule_window_frames}
              onChange={(v) => set("rule_window_frames", v)}
              min={1}
              max={60}
              step={1}
              disabled={readOnly}
              defaultValue={defaults.rule_window_frames}
              error={errors.rule_window_frames}
            />
            <NumberField
              id="hits"
              label="Sightings needed"
              hint="Frames in the window that must show the problem."
              value={draft.rule_min_hits}
              onChange={(v) => set("rule_min_hits", v)}
              min={1}
              max={60}
              step={1}
              disabled={readOnly}
              defaultValue={defaults.rule_min_hits}
              error={errors.rule_min_hits}
            />
            <NumberField
              id="near-miss"
              label="Forklift near-miss distance"
              hint="Alert when a person on foot is this many body heights from a forklift. 0 turns it off."
              value={draft.near_miss_distance}
              onChange={(v) => set("near_miss_distance", v)}
              min={0}
              max={5}
              step={0.25}
              disabled={readOnly}
              defaultValue={defaults.near_miss_distance}
              error={errors.near_miss_distance}
            />
            <div className="space-y-2">
              <span className="text-sm font-medium">Near-miss depth check</span>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={draft.near_miss_depth_check}
                  disabled={readOnly}
                  onChange={(e) => set("near_miss_depth_check", e.target.checked)}
                />
                Ignore people who only overlap a forklift in the picture
              </label>
              <p className="text-xs text-muted-foreground">
                Needs the person and forklift to look about the same distance from the camera. Default{" "}
                {defaults.near_miss_depth_check ? "on" : "off"}.
              </p>
            </div>
            <div className="space-y-2">
              <span className="text-sm font-medium">Heatmaps</span>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={draft.enable_heatmaps}
                  disabled={readOnly}
                  onChange={(e) => set("enable_heatmaps", e.target.checked)}
                />
                Save a "why it was flagged" heatmap with each alert
              </label>
              <p className="text-xs text-muted-foreground">Adds about 40 ms per alert. Default {defaults.enable_heatmaps ? "on" : "off"}.</p>
            </div>
          </div>

          <fieldset className="space-y-3" aria-describedby="weights-help">
            <legend className="text-sm font-medium">Risk score weights</legend>
            <p id="weights-help" className="text-xs text-muted-foreground">
              How much each factor counts towards an alert's risk score. They must add up to 1.
            </p>
            <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
              {WEIGHT_KEYS.map((k) => (
                <FormField key={k} id={`w-${k}`} label={WEIGHT_LABELS[k].label} hint={`${WEIGHT_LABELS[k].hint}. Default ${defaults.risk_weights[k]}.`}>
                  <Input
                    id={`w-${k}`}
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    disabled={readOnly}
                    value={Number.isFinite(draft.risk_weights[k]) ? draft.risk_weights[k] : ""}
                    aria-invalid={!!errors.risk_weights}
                    onChange={(e) =>
                      set("risk_weights", {
                        ...draft.risk_weights,
                        [k]: e.target.value === "" ? Number.NaN : Number(e.target.value),
                      })
                    }
                  />
                </FormField>
              ))}
            </div>
            <p className={errors.risk_weights ? "text-sm text-destructive" : "text-sm text-muted-foreground"} aria-live="polite">
              {errors.risk_weights ?? (
                <>
                  <Check className="mr-1 inline size-4" aria-hidden="true" />
                  Total {weightTotal.toFixed(2)}
                </>
              )}
            </p>
          </fieldset>

          <ModelPicker
            isAdmin={isAdmin}
            active={draft.active_model}
            savedActive={saved.active_model}
            defaultModel={defaults.active_model}
            onPick={(m) => set("active_model", m)}
          />

          {!readOnly && (
            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="outline" onClick={() => setDraft(pick(defaults))} disabled={sameValues(draft, pick(defaults))}>
                <RotateCcw /> Use defaults
              </Button>
              <Button variant="outline" onClick={() => setDraft(saved)} disabled={!dirty}>
                Discard changes
              </Button>
              <Button onClick={save} disabled={!dirty || Object.keys(errors).length > 0 || update.isPending}>
                <Save /> {update.isPending ? "Saving…" : "Save settings"}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}

function metric(v: number | null, digits = 3) {
  return v == null ? "—" : v.toFixed(digits);
}

function ModelPicker({
  isAdmin,
  active,
  savedActive,
  defaultModel,
  onPick,
}: {
  isAdmin: boolean;
  active: string;
  savedActive: string;
  defaultModel: string;
  onPick: (file: string) => void;
}) {
  const models = useModels(isAdmin);

  return (
    <section className="space-y-3" aria-labelledby="model-heading">
      <div>
        <h3 id="model-heading" className="flex items-center gap-2 text-sm font-medium">
          <Cpu className="size-4" aria-hidden="true" /> Detection model
        </h3>
        <p className="text-xs text-muted-foreground">
          Metrics are from the Construction-PPE validation split (12 classes). Default {defaultModel}.
        </p>
      </div>
      {!isAdmin ? (
        <p className="text-sm">
          In use: <span className="font-mono">{active}</span>
        </p>
      ) : models.isLoading ? (
        <TableSkeleton rows={2} cols={6} />
      ) : models.isError ? (
        <ErrorState error={models.error} onRetry={() => void models.refetch()} title="We couldn't list the models" />
      ) : !models.data?.length ? (
        <EmptyState
          icon={Cpu}
          title="No model files found"
          description="Put a trained .pt file in ml/weights and it shows up here."
        />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10">
                  <span className="sr-only">Pick</span>
                </TableHead>
                <TableHead>Model</TableHead>
                <TableHead className="text-right">mAP50</TableHead>
                <TableHead className="text-right">mAP50-95</TableHead>
                <TableHead className="text-right">Precision</TableHead>
                <TableHead className="text-right">Recall</TableHead>
                <TableHead className="text-right">CPU latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {models.data.map((m: ModelFile) => (
                <TableRow key={m.file} data-state={m.file === active ? "selected" : undefined}>
                  <TableCell>
                    <input
                      type="radio"
                      name="active-model"
                      className="size-4 accent-primary"
                      aria-label={`Use ${m.label}`}
                      checked={m.file === active}
                      onChange={() => onPick(m.file)}
                    />
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{m.label}</span>
                      {m.file === savedActive && <Badge variant="secondary">In use</Badge>}
                    </div>
                    <div className="text-xs text-muted-foreground">
                      <span className="font-mono">{m.file}</span> · {m.size_mb.toFixed(1)} MB
                      {m.metrics.epochs != null && ` · ${m.metrics.epochs} epochs`}
                      {m.source && ` · ${m.source}`}
                    </div>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{metric(m.metrics.map50)}</TableCell>
                  <TableCell className="text-right tabular-nums">{metric(m.metrics.map50_95)}</TableCell>
                  <TableCell className="text-right tabular-nums">{metric(m.metrics.precision)}</TableCell>
                  <TableCell className="text-right tabular-nums">{metric(m.metrics.recall)}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {m.metrics.latency_ms == null ? "—" : `${m.metrics.latency_ms.toFixed(0)} ms`}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  );
}

const VIOLATION_NAMES: Record<string, string> = {
  no_helmet: "No helmet",
  no_vest: "No vest",
  no_mask: "No mask",
  no_goggle: "No goggles",
  no_gloves: "No gloves",
  no_boots: "No boots",
  restricted_zone: "Restricted zone",
  fall: "Fall",
  near_miss: "Forklift near miss",
};

function FeedbackCard() {
  const stats = useFeedbackStats(true);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <GraduationCap className="size-4" aria-hidden="true" /> Learning from false positives
        </CardTitle>
        <CardDescription>
          Every alert an officer marks as a false positive keeps its frame. Download them as a training set to fine-tune the model
          (see docs/phase-9.md); the before/after check shows whether it helped.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {stats.isPending ? (
          <Skeleton className="h-16 w-full" />
        ) : stats.isError ? (
          <ErrorState error={stats.error} onRetry={() => stats.refetch()} />
        ) : stats.data.total === 0 ? (
          <EmptyState
            icon={GraduationCap}
            title="No false positives marked yet"
            description="When officers mark an alert as a false positive, it shows up here."
          />
        ) : (
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="space-y-1 text-sm">
              <p>
                <span className="text-2xl font-semibold tabular-nums">{stats.data.with_frame}</span> usable examples
                {stats.data.total > stats.data.with_frame && (
                  <span className="text-muted-foreground"> ({stats.data.total - stats.data.with_frame} without a saved frame)</span>
                )}
              </p>
              <p className="text-muted-foreground">
                {Object.entries(stats.data.by_violation)
                  .sort((a, b) => b[1] - a[1])
                  .map(([v, n]) => `${VIOLATION_NAMES[v] ?? v}: ${n}`)
                  .join(" · ")}
                {stats.data.last_at && ` · last marked ${formatDateTime(stats.data.last_at)}`}
              </p>
            </div>
            <Button asChild variant="outline" disabled={stats.data.with_frame === 0}>
              <a href={feedbackExportUrl()} download>
                <Download /> Download training set
              </a>
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
