// Thin client for the Overhead API.

export const API_URL: string = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ??
  (import.meta.env.DEV ? "http://localhost:8000" : "https://overhead-api.onrender.com");

export class ApiError extends Error {
  constructor(
    message: string,
    public status?: number,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Can't reach the Overhead API. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail || `HTTP ${res.status}`, res.status);
  }
  return (await res.json()) as T;
}

// ---- payload types ---------------------------------------------------------

export interface CatalogPayload {
  generated_at: string;
  count: number;
  fields: string[];
  lookups: Record<"type" | "cat" | "country" | "operator" | "orbit", string[]>;
  rows: (string | number | null)[][];
  refresh: { finished_at: string } | null;
}

export interface Pass {
  norad_id: number;
  name: string;
  rise: string;
  rise_azimuth: number;
  peak: string;
  peak_elevation: number;
  peak_azimuth: number;
  set: string;
  set_azimuth: number;
  duration_s: number;
  visible: boolean;
  visible_start: string | null;
  visible_end: string | null;
  visible_peak_elevation: number | null;
  sunlit_fraction: number;
  sun_altitude_at_peak: number;
  min_range_km: number;
  in_progress: boolean;
  path: [number, number, boolean][];
}

export interface PassesResponse {
  object: { norad_id: number; name: string; element_age_days?: number };
  observer?: { lat: number; lon: number };
  passes: Pass[];
  note?: string;
}

export interface TwilightSegment {
  start: string;
  end: string;
  phase: "day" | "civil" | "nautical" | "astronomical" | "night";
}

export interface VisibleResponse {
  observer: { lat: number; lon: number };
  window: { start: string; hours: number };
  twilight: TwilightSegment[];
  objects_considered: number;
  passes: Pass[];
}

export interface BrightObject {
  norad_id: number;
  name: string;
  orbit_class: string;
}

export interface ObjectDetail {
  norad_id: number;
  satcat: Record<string, string | number | boolean | null> | null;
  elements: Record<string, string | number | null> | null;
  derived?: {
    period_min: number;
    semi_major_axis_km: number;
    apogee_km: number;
    perigee_km: number;
    orbit_class: string;
    nodal_precession_deg_per_day: number;
    sun_synchronous: boolean;
    element_age_days: number;
  };
}

export interface Meta {
  last_refresh: { finished_at: string; details: Record<string, unknown> } | null;
  counts: { satcat: number; elements: number };
}

export type Stats = Record<string, unknown> & { computed_at?: string };

export interface Prediction {
  predicted: string;
  label: string;
  confidence: number;
  probabilities: Record<string, number>;
  features?: Record<string, number | null>;
  model_version?: string;
}

export interface Example {
  label: string;
  norad_id: number;
  name: string;
  inclination: number;
  apogee_km: number;
  perigee_km: number;
  size: string | null;
  category: string;
}
