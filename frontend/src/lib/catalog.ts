// Turning the compact /api/catalog payload into objects the UI can use.
import type { CatalogPayload } from "./api";

export interface CatalogObject {
  index: number; // position in the arrays shared with the propagation worker
  id: number;
  name: string;
  intl: string | null;
  epoch: string;
  mm: number;
  ecc: number;
  inc: number;
  raan: number;
  argp: number;
  ma: number;
  bstar: number;
  type: string;
  cat: string;
  country: string;
  operator: string;
  orbit: string;
  groups: string[];
  launch: string | null;
  bright: boolean;
}

export function decodeCatalog(p: CatalogPayload): CatalogObject[] {
  const f = Object.fromEntries(p.fields.map((name, i) => [name, i]));
  const L = p.lookups;
  return p.rows.map((r, index) => {
    const groups = String(r[f.groups] ?? "").split(",").filter(Boolean);
    return {
      index,
      id: r[f.id] as number,
      name: (r[f.name] as string) ?? "",
      intl: r[f.intl] as string | null,
      epoch: r[f.epoch] as string,
      mm: r[f.mm] as number,
      ecc: r[f.ecc] as number,
      inc: r[f.inc] as number,
      raan: r[f.raan] as number,
      argp: r[f.argp] as number,
      ma: r[f.ma] as number,
      bstar: (r[f.bstar] as number) ?? 0,
      type: L.type[r[f.type] as number],
      cat: L.cat[r[f.cat] as number],
      country: L.country[r[f.country] as number],
      operator: L.operator[r[f.operator] as number],
      orbit: L.orbit[r[f.orbit] as number],
      groups,
      launch: r[f.launch] as string | null,
      bright: groups.includes("visual") || groups.includes("stations"),
    };
  });
}

/** OMM record (the CelesTrak/CCSDS keys satellite.js expects). */
export function toOmm(o: CatalogObject) {
  return {
    OBJECT_NAME: o.name,
    OBJECT_ID: o.intl ?? "",
    EPOCH: o.epoch.replace("Z", ""),
    MEAN_MOTION: o.mm,
    ECCENTRICITY: o.ecc,
    INCLINATION: o.inc,
    RA_OF_ASC_NODE: o.raan,
    ARG_OF_PERICENTER: o.argp,
    MEAN_ANOMALY: o.ma,
    EPHEMERIS_TYPE: 0,
    CLASSIFICATION_TYPE: "U",
    NORAD_CAT_ID: o.id,
    ELEMENT_SET_NO: 999,
    REV_AT_EPOCH: 0,
    BSTAR: o.bstar,
    MEAN_MOTION_DOT: 0,
    MEAN_MOTION_DDOT: 0,
  };
}

export const CATEGORY_ORDER = ["Working satellite", "Inactive satellite", "Rocket body", "Debris", "Unknown"];
export const ORBIT_ORDER = ["LEO", "MEO", "GEO", "HEO", "Beyond GEO", "Unknown"];
