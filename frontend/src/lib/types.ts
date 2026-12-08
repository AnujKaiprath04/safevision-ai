// Types that mirror the backend Pydantic models (app/models/*.py).

export type Role = "admin" | "manager" | "officer";

export interface NotificationPrefs {
  sound: boolean;
  email: boolean;
  min_severity: "low" | "medium" | "high" | "critical";
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  is_active: boolean;
  notification_prefs: NotificationPrefs;
  tour_completed: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: User;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Admin",
  manager: "Site Manager",
  officer: "Safety Officer",
};

// ---- Cameras & zones (Phase 2) -------------------------------------------

export type SourceType = "rtsp" | "http" | "file" | "device";
export type CameraState = "starting" | "online" | "reconnecting" | "offline" | "disabled" | "error";

export interface CameraStatus {
  state: CameraState;
  fps: number;
  last_frame_at: string | null;
  message: string | null;
  model: string | null;
  people: number;
}

export interface Camera {
  id: string;
  name: string;
  location: string;
  source_type: SourceType;
  source_display: string;
  fps_target: number;
  enabled: boolean;
  is_demo: boolean;
  zone_count: number;
  status: CameraStatus;
  created_at: string;
  updated_at: string;
}

export type ZoneType = "restricted" | "ppe_required";
export type PPEItem = "helmet" | "vest" | "gloves" | "boots" | "goggles" | "mask";
export type Point = [number, number];

export interface Zone {
  id: string;
  camera_id: string;
  name: string;
  polygon: Point[];
  zone_type: ZoneType;
  criticality: number;
  required_ppe: PPEItem[];
  active: boolean;
  created_at: string;
  updated_at: string;
}

export const SOURCE_LABELS: Record<SourceType, string> = {
  rtsp: "IP camera (RTSP)",
  http: "Phone or web stream (HTTP)",
  file: "Video file",
  device: "Webcam on the server",
};

export const ZONE_TYPE_LABELS: Record<ZoneType, string> = {
  ppe_required: "Safety gear required",
  restricted: "No entry",
};

export const PPE_LABELS: Record<PPEItem, string> = {
  helmet: "Helmet",
  vest: "Hi-vis vest",
  gloves: "Gloves",
  boots: "Safety boots",
  goggles: "Goggles",
  mask: "Face mask",
};

export const CRITICALITY_LABELS: Record<number, string> = {
  1: "1 · Low",
  2: "2 · Moderate",
  3: "3 · Significant",
  4: "4 · High",
  5: "5 · Critical",
};

// ---- Incidents (Phase 3) -------------------------------------------------------------

export type Severity = "low" | "medium" | "high" | "critical";
export type IncidentStatus = "open" | "acknowledged" | "resolved" | "false_positive";
export type IncidentRule = "missing_ppe" | "restricted_zone" | "fall" | "near_miss";
export type IncidentAction = "acknowledge" | "resolve" | "false_positive" | "reopen";

export interface IncidentSummary {
  id: string;
  camera_id: string;
  camera_name: string | null;
  zone_id: string | null;
  zone_name: string | null;
  rule: IncidentRule;
  violation: string;
  title: string;
  severity: Severity;
  risk_score: number;
  status: IncidentStatus;
  confidence: number;
  detected_at: string;
  last_seen: string | null;
  sightings: number;
  has_heatmap: boolean;
}

export interface RiskFactor {
  name: string;
  label: string;
  value: number;
  weight: number;
  contribution: number;
  detail: string;
}

export interface Incident extends IncidentSummary {
  zone_type: ZoneType | null;
  track_id: number | null;
  bbox: [number, number, number, number];
  person_bbox: [number, number, number, number] | null;
  risk: { score: number; severity: Severity; factors: RiskFactor[] };
  first_seen: string;
  created_at: string;
  updated_at: string;
  rule_trace: string[];
  model_version: string;
  xai: { method: string; evidence_share: number; attention_lift: number; compute_ms: number } | null;
  timings: { persistence_s?: number; detect_to_store_ms?: number };
  delivery: { latency_ms: number; delivered_at: string } | null;
  history: { action: string; at: string; by: string | null; by_name: string | null; note: string | null }[];
}

export interface IncidentCounts {
  total: number;
  by_severity: Record<Severity, number>;
  today: number;
}

export interface LatencyStats {
  samples: number;
  p50_ms: number | null;
  p95_ms: number | null;
  max_ms: number | null;
  under_1s_share: number | null;
}

/** What the WebSocket sends for a new or updated incident. */
export interface IncidentEvent {
  type: "incident.created" | "incident.updated";
  published_at: string;
  incident: Pick<
    IncidentSummary,
    "id" | "camera_id" | "camera_name" | "zone_name" | "rule" | "violation" | "title" | "severity" | "risk_score" | "status" | "detected_at" | "has_heatmap"
  >;
}

export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

export const STATUS_LABELS: Record<IncidentStatus, string> = {
  open: "Open",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
  false_positive: "False positive",
};

export const RULE_LABELS: Record<IncidentRule, string> = {
  missing_ppe: "Missing safety gear",
  restricted_zone: "Restricted zone",
  fall: "Possible fall",
  near_miss: "Forklift near miss",
};

// ---- Analytics (Phase 4) -------------------------------------------------------------------

export interface AnalyticsRange {
  since: string;
  until: string;
  tz: string;
  camera_id: string | null;
}

export interface Kpis {
  range: AnalyticsRange;
  incidents: number;
  incidents_previous: number;
  by_severity: Record<Severity, number>;
  severe: number;
  open_now: number;
  incidents_today: number;
  /** 0..1, or null when no person was seen in a PPE zone. */
  compliance: number | null;
  compliance_previous: number | null;
  person_frames: number;
  mtta_s: number | null;
  mtta_n: number;
  mttr_s: number | null;
  mttr_n: number;
  false_positive_rate: number | null;
  reviewed: number;
  demo_incidents: number;
}

export interface TrendPoint extends Record<Severity, number> {
  start: string;
  total: number;
  compliance: number | null;
  person_frames: number;
}

export interface Trends {
  range: AnalyticsRange;
  unit: "hour" | "day";
  points: TrendPoint[];
}

export interface HeatmapRow {
  zone_id: string | null;
  zone_name: string;
  camera_name: string | null;
  hours: number[];
  total: number;
}

export interface ZoneHourHeatmap {
  range: AnalyticsRange;
  rows: HeatmapRow[];
  max: number;
}

export interface CameraStats {
  camera_id: string;
  camera_name: string;
  location: string | null;
  incidents: number;
  severe: number;
  open: number;
  false_positive_rate: number | null;
  mtta_s: number | null;
  mttr_s: number | null;
  compliance: number | null;
}

export interface ViolationStats {
  violation: string;
  label: string;
  rule: IncidentRule;
  incidents: number;
  false_positive_rate: number | null;
  avg_risk: number;
}

// ---- Phase 5: Safety Copilot and reports ----------------------------------------------------

export type DocumentStatus = "queued" | "indexing" | "ready" | "failed";

export interface KnowledgeDocument {
  id: string;
  title: string;
  filename: string;
  content_type: string;
  size: number;
  status: DocumentStatus;
  pages: number | null;
  chunks: number | null;
  error: string | null;
  demo: boolean;
  uploaded_by_name: string | null;
  created_at: string;
  indexed_at: string | null;
}

export type SourceKind = "document" | "incident" | "query";

export interface CopilotSource {
  n: number;
  kind: SourceKind;
  title: string;
  /** Opens the source: an API file URL for documents, an app route for incidents and counts. */
  url: string;
  snippet: string;
  page: number | null;
}

export interface CopilotToolCall {
  name: string;
  arguments?: Record<string, unknown>;
  source?: number;
  total?: number;
  error?: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  created_at: string;
  sources: CopilotSource[];
  cited: number[];
  mode: "llm" | "retrieval_only" | null;
  tool_calls: CopilotToolCall[];
  model: string | null;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  updated_at: string;
  message_count: number;
}

export interface ChatSession extends ChatSessionSummary {
  messages: ChatMessage[];
}

export interface ChatReply {
  session_id: string;
  message: ChatMessage;
}

export interface CopilotStatus {
  llm: boolean;
  model: string | null;
  documents: number;
  indexed_chunks: number | null;
}

export type ReportKind = "daily" | "weekly";
export type ReportStatus = "queued" | "running" | "ready" | "failed";

export interface ReportNarrative {
  summary: string;
  highlights: string[];
  recommendations: string[];
}

export interface ReportValidation {
  source: "llm" | "template";
  model: string | null;
  numbers_checked: number;
  /** AI text only: numbers written as placeholders and filled in from the database. */
  numbers_bound?: number;
  mismatches: string[];
  attempts: { numbers_checked?: number; mismatches?: string[]; error?: string }[];
}

export interface Report {
  id: string;
  kind: ReportKind;
  title: string;
  period_label: string;
  since: string;
  until: string;
  tz: string;
  status: ReportStatus;
  error: string | null;
  created_at: string;
  finished_at: string | null;
  requested_by_name: string | null;
  has_pdf: boolean;
  mismatches: number | null;
  narrative_source: "llm" | "template" | null;
  validation: ReportValidation | null;
  narrative: ReportNarrative | null;
}

// ---- Phase 6: settings, audit log, video analysis -------------------------------------------

export type RiskWeightKey = "hazard" | "zone" | "repeat" | "confidence" | "persistence";

export interface RuntimeSettingsValues {
  detect_confidence: number;
  alert_min_confidence: number;
  rule_window_frames: number;
  rule_min_hits: number;
  alert_cooldown_seconds: number;
  near_miss_distance: number;
  near_miss_depth_check: boolean;
  enable_heatmaps: boolean;
  active_model: string;
  risk_weights: Record<RiskWeightKey, number>;
}

export interface FeedbackStats {
  total: number;
  with_frame: number;
  by_violation: Record<string, number>;
  last_at: string | null;
}

export interface RuntimeSettings extends RuntimeSettingsValues {
  version: number;
  updated_at: string | null;
  updated_by_name: string | null;
  defaults: RuntimeSettingsValues;
}

export interface ModelFile {
  file: string;
  size_mb: number;
  label: string;
  metrics: {
    precision: number | null;
    recall: number | null;
    map50: number | null;
    map50_95: number | null;
    latency_ms: number | null;
    epochs: number | null;
  };
  source: string | null;
  active: boolean;
}

export interface AuditLog {
  id: string;
  ts: string;
  actor_id: string | null;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  changes: Record<string, unknown> | null;
  ip: string | null;
}

export type VideoJobStatus = "queued" | "running" | "done" | "failed" | "cancelled";
export type PpeItem = "helmet" | "vest" | "mask" | "goggles" | "gloves" | "boots";

export interface VideoJob {
  id: string;
  title: string;
  filename: string;
  size: number;
  status: VideoJobStatus;
  progress: number;
  required_ppe: PpeItem[];
  sample_fps: number;
  duration_s: number | null;
  native_fps: number | null;
  frames_total: number | null;
  frames_done: number | null;
  findings_count: number;
  by_violation: Record<string, number>;
  by_severity: Record<string, number>;
  processing_s: number | null;
  speed: number | null;
  model: string | null;
  error: string | null;
  cancel_requested: boolean;
  created_by_name: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface VideoTimeline {
  step_s: number;
  points: { t: number; people: number; violations: Record<string, number> }[];
}

export interface VideoFinding {
  id: string;
  rule: IncidentRule;
  rule_label: string;
  violation: string;
  title: string;
  t_start: number;
  t_alert: number;
  t_end: number;
  confidence: number;
  risk_score: number;
  severity: Severity;
  risk: { score: number; severity: Severity; factors: RiskFactor[] };
  rule_trace: string[];
  sightings: number;
  bbox: number[];
}

// ---- Phase 9: shift handover -----------------------------------------------------------------

export interface HandoverOpenItem {
  id: string;
  title: string;
  severity: Severity;
  risk_score: number | null;
  zone: string;
  camera: string | null;
  detected_label: string;
  age_s: number;
  acknowledged: boolean;
}

export interface HandoverFacts {
  incidents: number;
  severe: number;
  by_severity: Record<Severity, number>;
  previous_shift_incidents: number;
  violations: { label: string; incidents: number }[];
  hotspots: { zone: string; camera: string | null; incidents: number; severe: number }[];
  closed_in_shift: number;
  false_positives_in_shift: number;
  open_at_end: number;
  unacknowledged_at_end: number;
  severe_open_at_end: number;
  oldest_open_age_s: number | null;
  open_items: HandoverOpenItem[];
}

export interface Handover {
  id: string;
  source: "schedule" | "manual";
  shift_label: string;
  shift_start: string;
  shift_end: string;
  until: string;
  tz: string;
  status: ReportStatus;
  error: string | null;
  created_at: string;
  finished_at: string | null;
  requested_by_name: string | null;
  facts: HandoverFacts | null;
  narrative: ReportNarrative | null;
  validation: ReportValidation | null;
  received_by_name: string | null;
  received_at: string | null;
  received_note: string | null;
}
