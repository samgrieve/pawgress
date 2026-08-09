/** Thin typed wrapper over fetch. */

import type {
  AuthState,
  Feed,
  HealthNote,
  HealthNoteKind,
  HealthTag,
  Medication,
  MedicationDose,
  MedicationDoseStatus,
  Milestone,
  NotificationEntry,
  Period,
  Person,
  Pet,
  Photo,
  PhotoAttachableType,
  PottyEvent,
  PottyKind,
  PottySummary,
  Settings,
  Stats,
  Status,
  Walk,
  Weight,
  WeightSeries,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
    credentials: "same-origin",
    ...init,
  });

  if (!response.ok) {
    // FastAPI puts the human-readable reason in `detail`; surface it rather
    // than a bare status code, since these end up in on-screen toasts.
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) });
const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });

// Multipart uploads skip the JSON `Content-Type` header entirely — the
// browser sets it (with the right boundary) when the body is a `FormData`.
async function upload<T>(path: string, form: FormData): Promise<T> {
  const response = await fetch(path, { method: "POST", credentials: "same-origin", body: form });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  status: (petId?: number) =>
    request<Status>(`/api/status${petId ? `?pet_id=${petId}` : ""}`),

  // People and pets
  people: (includeInactive = false) =>
    request<Person[]>(`/api/people?include_inactive=${includeInactive}`),
  createPerson: (body: Partial<Person>) => post<Person>("/api/people", body),
  updatePerson: (id: number, body: Partial<Person>) => patch<Person>(`/api/people/${id}`, body),
  deletePerson: (id: number) => request<Person>(`/api/people/${id}`, { method: "DELETE" }),
  pets: (includeInactive = false) => request<Pet[]>(`/api/pets?include_inactive=${includeInactive}`),
  createPet: (body: Partial<Pet>) => post<Pet>("/api/pets", body),
  updatePet: (id: number, body: Partial<Pet>) => patch<Pet>(`/api/pets/${id}`, body),

  // Logging
  logFeed: (body: {
    person_id: number;
    pet_id?: number;
    occurred_at?: string;
    source?: string;
    confirm?: boolean;
  }) => post<Feed>("/api/feeds", body),
  feeds: (limit = 50) => request<Feed[]>(`/api/feeds?limit=${limit}`),
  updateFeed: (id: number, body: { person_id?: number; occurred_at?: string; note?: string }) =>
    patch<Feed>(`/api/feeds/${id}`, body),
  deleteFeed: (id: number) => request<void>(`/api/feeds/${id}`, { method: "DELETE" }),

  activeWalk: () => request<Walk | null>("/api/walks/active"),
  startWalk: (body: { person_id: number; also_person_ids?: number[]; source?: string }) =>
    post<Walk>("/api/walks/start", body),
  endWalk: () => post<Walk>("/api/walks/end", {}),
  walks: (limit = 50) => request<Walk[]>(`/api/walks?limit=${limit}`),
  createManualWalk: (body: {
    person_id: number;
    also_person_ids?: number[];
    started_at: string;
    ended_at: string;
  }) => post<Walk>("/api/walks/manual", body),
  updateWalk: (
    id: number,
    body: {
      person_id?: number;
      also_person_ids?: number[];
      started_at?: string;
      ended_at?: string;
      is_estimated?: boolean;
      note?: string;
    },
  ) => patch<Walk>(`/api/walks/${id}`, body),
  deleteWalk: (id: number) => request<void>(`/api/walks/${id}`, { method: "DELETE" }),
  confirmWalk: (token: string) => post<Walk>(`/api/walks/confirm/${token}`, {}),

  // Potty
  logPotty: (body: {
    kind: PottyKind;
    pet_id?: number;
    person_id?: number | null;
    occurred_at?: string;
    consistency?: number | null;
    was_accident?: boolean;
    note?: string;
    source?: string;
    confirm?: boolean;
  }) => post<PottyEvent>("/api/potty", body),
  potty: (limit = 50) => request<PottyEvent[]>(`/api/potty?limit=${limit}`),
  pottySummary: (days = 14) => request<PottySummary>(`/api/potty/summary?days=${days}`),
  updatePotty: (
    id: number,
    body: {
      kind?: PottyKind;
      person_id?: number | null;
      occurred_at?: string;
      consistency?: number | null;
      was_accident?: boolean;
      note?: string;
    },
  ) => patch<PottyEvent>(`/api/potty/${id}`, body),
  deletePotty: (id: number) => request<void>(`/api/potty/${id}`, { method: "DELETE" }),

  // Weight and health
  logWeight: (body: {
    value_kg: number;
    pet_id?: number;
    person_id?: number | null;
    occurred_at?: string;
    note?: string;
    source?: string;
  }) => post<Weight>("/api/weights", body),
  weights: (limit = 50) => request<Weight[]>(`/api/weights?limit=${limit}`),
  weightSeries: (days = 365) => request<WeightSeries>(`/api/weights/series?days=${days}`),
  updateWeight: (
    id: number,
    body: { value_kg?: number; person_id?: number | null; occurred_at?: string; note?: string },
  ) => patch<Weight>(`/api/weights/${id}`, body),
  deleteWeight: (id: number) => request<void>(`/api/weights/${id}`, { method: "DELETE" }),

  healthNotes: (params: { kind?: HealthNoteKind; tag?: string; open?: boolean } = {}) => {
    const query = new URLSearchParams();
    if (params.kind) query.set("kind", params.kind);
    if (params.tag) query.set("tag", params.tag);
    if (params.open) query.set("open", "true");
    const suffix = query.toString();
    return request<HealthNote[]>(`/api/health/notes${suffix ? `?${suffix}` : ""}`);
  },
  logHealthNote: (body: {
    kind: HealthNoteKind;
    body: string;
    pet_id?: number;
    person_id?: number | null;
    occurred_at?: string;
    tags?: string[];
    resolved_at?: string;
    source?: string;
  }) => post<HealthNote>("/api/health/notes", body),
  updateHealthNote: (
    id: number,
    body: {
      kind?: HealthNoteKind;
      body?: string;
      person_id?: number | null;
      occurred_at?: string;
      tags?: string[];
      resolved_at?: string;
      /** `resolved_at: null` is unsendable over PATCH, so reopening is a flag. */
      reopen?: boolean;
    },
  ) => patch<HealthNote>(`/api/health/notes/${id}`, body),
  deleteHealthNote: (id: number) =>
    request<void>(`/api/health/notes/${id}`, { method: "DELETE" }),

  healthTags: () => request<HealthTag[]>("/api/health/tags"),
  renameHealthTag: (id: number, label: string) =>
    patch<HealthTag>(`/api/health/tags/${id}`, { label }),
  deleteHealthTag: (id: number) => request<void>(`/api/health/tags/${id}`, { method: "DELETE" }),

  // Medications
  medications: (includeInactive = false) =>
    request<Medication[]>(`/api/medications?include_inactive=${includeInactive}`),
  createMedication: (body: {
    name: string;
    pet_id?: number;
    dosage?: string;
    instructions?: string;
    schedule_times?: string[];
    start_date?: string;
    end_date?: string;
    prescribing_vet?: string;
  }) => post<Medication>("/api/medications", body),
  updateMedication: (
    id: number,
    body: {
      name?: string;
      dosage?: string;
      instructions?: string;
      schedule_times?: string[];
      start_date?: string;
      end_date?: string;
      /** `end_date: null` is unsendable over PATCH, so reopening is a flag. */
      reopen?: boolean;
      prescribing_vet?: string;
      is_active?: boolean;
    },
  ) => patch<Medication>(`/api/medications/${id}`, body),
  deleteMedication: (id: number) => request<void>(`/api/medications/${id}`, { method: "DELETE" }),

  medicationDoses: (medicationId: number, limit = 50) =>
    request<MedicationDose[]>(`/api/medications/${medicationId}/doses?limit=${limit}`),
  logMedicationDose: (
    medicationId: number,
    body: {
      person_id?: number | null;
      occurred_at?: string;
      status?: MedicationDoseStatus;
      note?: string;
      source?: string;
    },
  ) => post<MedicationDose>(`/api/medications/${medicationId}/doses`, body),
  updateMedicationDose: (
    id: number,
    body: {
      person_id?: number | null;
      occurred_at?: string;
      status?: MedicationDoseStatus;
      note?: string;
    },
  ) => patch<MedicationDose>(`/api/medications/doses/${id}`, body),
  deleteMedicationDose: (id: number) =>
    request<void>(`/api/medications/doses/${id}`, { method: "DELETE" }),

  // Photos
  photos: (attachableType: PhotoAttachableType, attachableId: number) =>
    request<Photo[]>(
      `/api/photos?attachable_type=${attachableType}&attachable_id=${attachableId}`,
    ),
  uploadPhoto: (
    attachableType: PhotoAttachableType,
    attachableId: number,
    file: File,
    petId?: number,
  ) => {
    const form = new FormData();
    form.set("attachable_type", attachableType);
    form.set("attachable_id", String(attachableId));
    if (petId != null) form.set("pet_id", String(petId));
    form.set("file", file);
    return upload<Photo>("/api/photos", form);
  },
  deletePhoto: (id: number) => request<void>(`/api/photos/${id}`, { method: "DELETE" }),

  // Stats and milestones
  stats: (period: Period) => request<Stats>(`/api/stats?period=${period}`),
  milestones: () => request<Milestone[]>("/api/milestones"),
  createMilestone: (body: Partial<Milestone>) => post<Milestone>("/api/milestones", body),
  updateMilestone: (id: number, body: Partial<Milestone>) =>
    patch<Milestone>(`/api/milestones/${id}`, body),
  deleteMilestone: (id: number) => request<void>(`/api/milestones/${id}`, { method: "DELETE" }),
  seedMilestones: () => post<Milestone[]>("/api/milestones/seed", {}),

  // Settings and access
  settings: () => request<Settings>("/api/settings"),
  updateSettings: (body: Partial<Settings>) => patch<Settings>("/api/settings", body),
  setup: (body: {
    household_name: string;
    timezone: string;
    pets: { name: string; species?: string; emoji?: string }[];
    people: { name: string; colour?: string; emoji?: string }[];
    seed_milestones?: boolean;
  }) => post<Settings>("/api/setup", body),

  authState: () => request<AuthState>("/api/auth/state"),
  login: (password: string, trustDevice: boolean) =>
    post<AuthState>("/api/auth/login", { password, trust_device: trustDevice }),
  logout: () => post<AuthState>("/api/auth/logout", {}),
  setPassword: (password: string) => post<AuthState>("/api/auth/password", { password }),

  notifications: () => request<NotificationEntry[]>("/api/notifications"),
  testNotification: () =>
    post<{ success: boolean; channel: string; error: string }>("/api/notifications/test", {}),
};
