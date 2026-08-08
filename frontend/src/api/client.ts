/** Thin typed wrapper over fetch. */

import type {
  AuthState,
  Feed,
  Milestone,
  NotificationEntry,
  Period,
  Person,
  Pet,
  Settings,
  Stats,
  Status,
  Walk,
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
