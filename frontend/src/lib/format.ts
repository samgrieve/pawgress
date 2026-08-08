/** Display helpers. All times render in the household's timezone. */

import type { WeightUnit } from "../api/types";

export function formatDuration(minutes: number | null | undefined): string {
  if (minutes == null) return "—";
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${hours}h` : `${hours}h ${rest}m`;
}

export function formatClock(iso: string | null | undefined, timezone?: string): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: timezone,
  });
}

export function formatDate(iso: string | null | undefined, timezone?: string): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: timezone,
  });
}

export function formatDateTime(iso: string | null | undefined, timezone?: string): string {
  if (!iso) return "—";
  return `${formatDate(iso, timezone)}, ${formatClock(iso, timezone)}`;
}

/** "3 days ago", "just now" — for history lists where exact times are noise. */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return "—";
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} ${days === 1 ? "day" : "days"} ago`;
  const months = Math.floor(days / 30);
  return `${months} ${months === 1 ? "month" : "months"} ago`;
}

/** Elapsed time for a walk in progress, as a live-updating h:mm:ss clock. */
export function elapsedSince(iso: string): string {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  const pad = (value: number) => value.toString().padStart(2, "0");
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(rest)}` : `${minutes}:${pad(rest)}`;
}

/**
 * Weights are stored in kilograms and converted here and only here, so the
 * display unit can change without anything upstream knowing about it.
 */
export const LB_PER_KG = 2.2046226218487757;

export function toDisplayWeight(kg: number, unit: WeightUnit): number {
  return unit === "lb" ? kg * LB_PER_KG : kg;
}

export function fromDisplayWeight(value: number, unit: WeightUnit): number {
  return unit === "lb" ? value / LB_PER_KG : value;
}

export function formatWeight(
  kg: number | null | undefined,
  unit: WeightUnit = "kg",
  digits = 1,
): string {
  if (kg == null) return "—";
  return `${toDisplayWeight(kg, unit).toFixed(digits)} ${unit}`;
}

/** A signed delta, so a gain reads "+0.3 kg" rather than an ambiguous "0.3 kg". */
export function formatWeightDelta(kg: number | null | undefined, unit: WeightUnit = "kg"): string {
  if (kg == null) return "—";
  const converted = toDisplayWeight(kg, unit);
  const sign = converted > 0 ? "+" : converted < 0 ? "−" : "";
  return `${sign}${Math.abs(converted).toFixed(2)} ${unit}`;
}

/**
 * Whole local days between an instant and now, counted by calendar date rather
 * than by dividing elapsed milliseconds — an open note started late yesterday
 * evening should read "1 day", not "0 days".
 */
export function daysSince(iso: string | null | undefined, timezone?: string): number | null {
  if (!iso) return null;
  const asDate = (value: Date) =>
    new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(value);
  const then = Date.parse(`${asDate(new Date(iso))}T00:00:00Z`);
  const today = Date.parse(`${asDate(new Date())}T00:00:00Z`);
  return Math.max(0, Math.round((today - then) / 86_400_000));
}

/** "9 days", "today" — the headline on an unresolved note. */
export function formatDaysSince(iso: string | null | undefined, timezone?: string): string {
  const days = daysSince(iso, timezone);
  if (days == null) return "—";
  if (days === 0) return "today";
  return `${days} ${days === 1 ? "day" : "days"}`;
}

export function joinNames(names: string[]): string {
  if (names.length === 0) return "Someone";
  if (names.length === 1) return names[0];
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** Datetime-local input value in a given timezone, for the history editor. */
export function toLocalInputValue(iso: string, timezone?: string): string {
  const date = new Date(iso);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date);
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/**
 * Turn a datetime-local value back into a UTC instant, interpreting the typed
 * wall-clock time as being in the household's timezone rather than the
 * browser's — someone correcting Tuesday's walk from a phone abroad should
 * still be editing Tuesday as the household saw it.
 */
export function fromLocalInputValue(value: string, timezone?: string): string {
  const asUtc = new Date(`${value}:00Z`);
  if (!timezone) return new Date(value).toISOString();
  // Measure the zone's offset at that moment, then correct for it.
  const formatted = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    timeZoneName: "longOffset",
  }).format(asUtc);
  const match = formatted.match(/GMT([+-]\d{2}):(\d{2})/);
  if (!match) return asUtc.toISOString();
  const offsetMinutes = Number(match[1]) * 60 + Math.sign(Number(match[1])) * Number(match[2]);
  return new Date(asUtc.getTime() - offsetMinutes * 60_000).toISOString();
}
