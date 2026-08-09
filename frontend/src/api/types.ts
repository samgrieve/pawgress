/** Mirrors the backend's Pydantic schemas. Keep in step with app/schemas.py. */

export type Period = "today" | "week" | "month" | "all";

export interface Person {
  id: number;
  name: string;
  colour: string;
  emoji: string;
  display_order: number;
  is_active: boolean;
}

export interface Pet {
  id: number;
  name: string;
  species: string;
  emoji: string;
  display_order: number;
  is_active: boolean;
}

export interface Walker {
  person_id: number;
  name: string;
  colour: string;
  emoji: string;
  is_primary: boolean;
}

export interface Walk {
  id: number;
  pet_id: number;
  pet_name: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number | null;
  duration_mins: number | null;
  is_estimated: boolean;
  counts_for_records: boolean;
  in_progress: boolean;
  walkers: Walker[];
  note: string;
  source: string;
  edited_at: string | null;
}

export interface Feed {
  id: number;
  pet_id: number;
  pet_name: string;
  person_id: number;
  person_name: string;
  occurred_at: string;
  meal: "morning" | "evening";
  note: string;
  source: string;
  edited_at: string | null;
}

export interface LastFed {
  at: string | null;
  person_name: string | null;
}

export type PottyKind = "pee" | "poo" | "both";

export interface PottyEvent {
  id: number;
  pet_id: number;
  pet_name: string;
  /** Null on a one-tap kiosk log — nobody is asked who noticed. */
  person_id: number | null;
  person_name: string | null;
  occurred_at: string;
  kind: PottyKind;
  /** Purina faecal score, 1–7. Null for a pee. */
  consistency: number | null;
  was_accident: boolean;
  note: string;
  source: string;
  edited_at: string | null;
}

export interface LastPotty {
  at: string | null;
  kind: PottyKind | null;
  person_name: string | null;
}

export interface PottyDay {
  local_date: string;
  pees: number;
  poos: number;
  accidents: number;
}

export interface PottySummary {
  days: PottyDay[];
  total: number;
  accidents: number;
  per_day: number;
}

export type WeightUnit = "kg" | "lb";

export interface Weight {
  id: number;
  pet_id: number;
  pet_name: string;
  person_id: number | null;
  person_name: string | null;
  occurred_at: string;
  /** Always kilograms. Convert for display with `formatWeight`. */
  value_kg: number;
  note: string;
  source: string;
  edited_at: string | null;
}

export interface WeightPoint {
  occurred_at: string;
  value_kg: number;
}

export interface WeightSeries {
  points: WeightPoint[];
  latest: WeightPoint | null;
  change_kg: number | null;
  change_kg_30d: number | null;
  unit: WeightUnit;
}

export type HealthNoteKind = "symptom" | "vet" | "behaviour" | "incident" | "other";

export interface HealthNote {
  id: number;
  pet_id: number;
  pet_name: string;
  person_id: number | null;
  person_name: string | null;
  occurred_at: string;
  kind: HealthNoteKind;
  body: string;
  tags: string[];
  /** Null means still going. */
  resolved_at: string | null;
  source: string;
  edited_at: string | null;
}

export interface HealthTag {
  id: number;
  slug: string;
  label: string;
  is_suggested: boolean;
  note_count: number;
}

export type MedicationDoseStatus = "given" | "skipped" | "missed";
export type PhotoAttachableType = "medication" | "medication_dose";

export interface Medication {
  id: number;
  pet_id: number;
  pet_name: string;
  name: string;
  dosage: string;
  instructions: string;
  /** Local "HH:MM" times. Empty = as-needed, no reminder. */
  schedule_times: string[];
  start_date: string;
  /** Null means ongoing. */
  end_date: string | null;
  prescribing_vet: string;
  is_active: boolean;
  edited_at: string | null;
}

export interface MedicationDose {
  id: number;
  medication_id: number;
  medication_name: string;
  pet_id: number;
  person_id: number | null;
  person_name: string | null;
  occurred_at: string;
  status: MedicationDoseStatus;
  note: string;
  source: string;
  edited_at: string | null;
}

export interface Photo {
  id: number;
  pet_id: number;
  attachable_type: PhotoAttachableType;
  attachable_id: number;
  url: string;
  content_type: string;
  size_bytes: number;
  person_id: number | null;
  person_name: string | null;
  /** True once the background push to Immich has succeeded. */
  immich_synced: boolean;
  source: string;
  created_at: string;
}

export interface Status {
  household_name: string;
  timezone: string;
  local_time: string;
  pets: Pet[];
  people: Person[];
  walk_in_progress: boolean;
  current_walk: Walk | null;
  walkers_out: string[];
  walks_today: number;
  walk_minutes_today: number;
  feeds_today: number;
  fed_morning: LastFed;
  fed_evening: LastFed;
  streak_days: number;
  daily_walk_target: number;
  setup_complete: boolean;
  last_potty: LastPotty;
  potty_today: number;
  accidents_today: number;
  latest_weight: WeightPoint | null;
  weight_unit: WeightUnit;
  open_health_notes: number;
}

export interface PersonStat {
  person_id: number;
  name: string;
  colour: string;
  emoji: string;
  walks: number;
  walk_minutes: number;
  feeds: number;
}

/** A best-walk record. Named to avoid shadowing TypeScript's built-in `Record`. */
export interface WalkRecord {
  walk_id: number | null;
  duration_mins: number | null;
  holders: string[];
  achieved_on: string | null;
}

export interface Totals {
  walks: number;
  walk_minutes: number;
  feeds: number;
  potty: number;
  accidents: number;
}

export interface Milestone {
  id: number;
  key: string;
  label: string;
  description: string;
  distance_km: number;
  source: string;
  sort_order: number;
  is_active: boolean;
  achieved: boolean;
  achieved_at: string | null;
  achieved_by: string | null;
}

export interface MilestoneProgress {
  total_minutes: number;
  total_km: number;
  pace_kmh: number;
  reached: Milestone | null;
  next: Milestone | null;
  km_to_next: number | null;
  percent_to_next: number | null;
}

export interface Stats {
  period: Period;
  starts_at: string | null;
  ends_at: string | null;
  totals: Totals;
  per_person: PersonStat[];
  longest_walk_week: WalkRecord;
  longest_walk_all_time: WalkRecord;
  streak_days: number;
  all_time: Totals;
  milestones: MilestoneProgress;
}

export interface Settings {
  household_name: string;
  timezone: string;
  feed_cutoff_hour: number;
  walk_checkin_after_mins: number;
  walk_checkin_repeat_mins: number;
  walk_autoclose_grace_mins: number;
  walk_estimated_duration_mins: number;
  daily_walk_target: number;
  evening_reminder_enabled: boolean;
  evening_reminder_time: string;
  weekly_summary_enabled: boolean;
  weekly_summary_weekday: number;
  weekly_summary_time: string;
  walking_pace_kmh: number;
  weight_unit: WeightUnit;
  notify_channel: string;
  notify_config: Record<string, unknown>;
  event_webhook_url: string;
  public_base_url: string;
  iframe_ancestors: string;
  immich_base_url: string;
  immich_api_key: string;
  immich_album_id: string;
  immich_album_name: string;
  setup_complete: boolean;
  password_set: boolean;
}

export interface AuthState {
  password_required: boolean;
  authenticated: boolean;
}

export interface NotificationEntry {
  id: number;
  kind: string;
  title: string;
  body: string;
  channel: string;
  success: boolean;
  error: string;
  sent_at: string;
}
