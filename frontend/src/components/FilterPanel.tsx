import { useMemo, useState } from "react";
import type { CatalogObject } from "../lib/catalog";
import { CATEGORY_ORDER, ORBIT_ORDER } from "../lib/catalog";
import { CATEGORY_COLORS } from "../lib/colors";
import { nf } from "../lib/format";

export interface Filters {
  cats: Set<string>;
  orbits: Set<string>;
  country: string;
  operator: string;
  brightOnly: boolean;
}

export const defaultFilters = (): Filters => ({
  cats: new Set(CATEGORY_ORDER),
  orbits: new Set(ORBIT_ORDER),
  country: "",
  operator: "",
  brightOnly: false,
});

export function matches(o: CatalogObject, f: Filters): boolean {
  return (
    f.cats.has(o.cat) &&
    f.orbits.has(o.orbit) &&
    (!f.country || o.country === f.country) &&
    (!f.operator || o.operator === f.operator) &&
    (!f.brightOnly || o.bright)
  );
}

interface Props {
  objects: CatalogObject[];
  filters: Filters;
  setFilters: (f: Filters) => void;
  shownCount: number;
  sunlit: number;
  shadow: number;
  onPick: (index: number) => void;
}

function toggle(set: Set<string>, value: string): Set<string> {
  const next = new Set(set);
  if (next.has(value)) next.delete(value);
  else next.add(value);
  return next;
}

function countBy(objects: CatalogObject[], key: (o: CatalogObject) => string) {
  const m = new Map<string, number>();
  for (const o of objects) m.set(key(o), (m.get(key(o)) ?? 0) + 1);
  return m;
}

export default function FilterPanel({ objects, filters, setFilters, shownCount, sunlit, shadow, onPick }: Props) {
  const [query, setQuery] = useState("");
  // Open by default on desktop; on phones the globe gets the screen first.
  const [open, setOpen] = useState(() => typeof window === "undefined" || window.matchMedia("(min-width: 761px)").matches);
  const catCounts = useMemo(() => countBy(objects, (o) => o.cat), [objects]);
  const orbitCounts = useMemo(() => countBy(objects, (o) => o.orbit), [objects]);
  const countries = useMemo(
    () => [...countBy(objects, (o) => o.country)].sort((a, b) => b[1] - a[1]),
    [objects],
  );
  const operators = useMemo(
    () => [...countBy(objects, (o) => o.operator)].filter(([k]) => k !== "Debris" && k !== "Rocket body").sort((a, b) => b[1] - a[1]),
    [objects],
  );

  const results = useMemo(() => {
    const q = query.trim().toUpperCase();
    if (q.length < 2 && !/^\d+$/.test(q)) return [];
    const out: CatalogObject[] = [];
    for (const o of objects) {
      if (String(o.id) === q || o.name.toUpperCase().includes(q) || (o.intl ?? "").startsWith(q)) {
        out.push(o);
        if (out.length >= 8) break;
      }
    }
    return out;
  }, [query, objects]);

  const pick = (o: CatalogObject) => {
    onPick(o.index);
    setQuery("");
  };

  return (
    <aside className={`panel filter-panel${open ? "" : " collapsed"}`} aria-label="Search and filters">
      <div className="filter-head">
        <div className="search">
          <label className="sr-only" htmlFor="search">
            Search by name, NORAD number or launch designator
          </label>
          <input
            id="search"
            className="input"
            placeholder="Name or NORAD number"
            value={query}
            autoComplete="off"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && results[0]) pick(results[0]);
              if (e.key === "Escape") setQuery("");
            }}
          />
          {results.length > 0 && (
            <ul className="results" role="listbox">
              {results.map((o) => (
                <li key={o.id}>
                  <button onClick={() => pick(o)}>
                    <span className="swatch" style={{ background: CATEGORY_COLORS[o.cat] }} />
                    <span>{o.name}</span>
                    <span className="faint data">{o.id}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <button className="btn collapse-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide filters" : "Filters"}
        </button>
      </div>

      {open && (
        <div className="filter-body">
          <p className="count">
            <strong className="data">{nf.format(shownCount)}</strong>{" "}
            <span className="muted">of {nf.format(objects.length)} objects shown</span>
          </p>
          <p className="small muted sunlight-line">
            <span className="sun-dot" aria-hidden="true" /> {nf.format(sunlit)} in sunlight, {nf.format(shadow)} in Earth's shadow
          </p>

          <fieldset>
            <legend>Object type</legend>
            <div className="legend-list">
              {CATEGORY_ORDER.map((cat) => (
                <button
                  key={cat}
                  className="legend-item"
                  aria-pressed={filters.cats.has(cat)}
                  onClick={() => setFilters({ ...filters, cats: toggle(filters.cats, cat) })}
                >
                  <span className="swatch" style={{ background: CATEGORY_COLORS[cat] }} />
                  <span>{cat}</span>
                  <span className="data faint">{nf.format(catCounts.get(cat) ?? 0)}</span>
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Orbit</legend>
            <div className="chips">
              {ORBIT_ORDER.filter((o) => orbitCounts.get(o)).map((orbit) => (
                <button
                  key={orbit}
                  className="chip"
                  aria-pressed={filters.orbits.has(orbit)}
                  onClick={() => setFilters({ ...filters, orbits: toggle(filters.orbits, orbit) })}
                  title={`${nf.format(orbitCounts.get(orbit) ?? 0)} objects`}
                >
                  {orbit}
                </button>
              ))}
            </div>
          </fieldset>

          <label className="field">
            <span>Country or organisation</span>
            <select className="input" value={filters.country} onChange={(e) => setFilters({ ...filters, country: e.target.value })}>
              <option value="">All</option>
              {countries.map(([c, n]) => (
                <option key={c} value={c}>
                  {c} ({nf.format(n)})
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Operator</span>
            <select className="input" value={filters.operator} onChange={(e) => setFilters({ ...filters, operator: e.target.value })}>
              <option value="">All</option>
              {operators.map(([c, n]) => (
                <option key={c} value={c}>
                  {c} ({nf.format(n)})
                </option>
              ))}
            </select>
          </label>

          <label className="check">
            <input type="checkbox" checked={filters.brightOnly} onChange={(e) => setFilters({ ...filters, brightOnly: e.target.checked })} />
            Only objects bright enough to see by eye
          </label>

          <button className="link-btn" onClick={() => setFilters(defaultFilters())}>
            Reset filters
          </button>
        </div>
      )}
    </aside>
  );
}
