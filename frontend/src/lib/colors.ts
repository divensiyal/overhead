// Category colours. Validated with the dataviz palette checker on the panel
// surface (#15223D): blue / aqua / red pass every pairing (red-aqua is in the
// CVD warning band, so debris also gets a distinct marker shape in charts);
// inactive and unknown objects use neutral greys as context.

export const CATEGORY_COLORS: Record<string, string> = {
  "Working satellite": "#338ced",
  "Inactive satellite": "#a3adc2",
  "Rocket body": "#00a888",
  Debris: "#eb6263",
  Unknown: "#6b7590",
};

// Launch countries: the validated default dark categorical order, Other in grey.
export const COUNTRY_COLORS: Record<string, string> = {
  USA: "#338ced",
  China: "#e76624",
  Russia: "#00a888",
  Europe: "#d28e05",
  India: "#e24d8b",
  Japan: "#0aac23",
  Other: "#6b7590",
};

export const POPULATION_COLORS: Record<string, string> = {
  Payloads: "#338ced",
  "Rocket bodies": "#00a888",
  Debris: "#eb6263",
  Unknown: "#6b7590",
};

export const CLASS_COLORS: Record<string, string> = {
  working_satellite: "#338ced",
  rocket_body: "#00a888",
  debris: "#eb6263",
};

export const SUNLIT = "#f4b942";
export const SURFACE = "#15223d";
export const GRID = "rgba(230,234,242,0.10)";
export const AXIS = "rgba(230,234,242,0.25)";
export const INK2 = "#a3adc2";

export function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
