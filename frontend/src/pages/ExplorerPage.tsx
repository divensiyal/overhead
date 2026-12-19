import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import ChartFrame, { ChartTooltip } from "../components/ChartFrame";
import Status from "../components/Status";
import type { Stats } from "../lib/api";
import { CATEGORY_ORDER } from "../lib/catalog";
import { AXIS, CATEGORY_COLORS, COUNTRY_COLORS, GRID, INK2, POPULATION_COLORS, SURFACE } from "../lib/colors";
import { nf, pct } from "../lib/format";
import { useApi } from "../lib/useApi";

type Row = Record<string, number | string>;
interface Series {
  series: string[];
  rows: Row[];
}
interface Summary {
  on_orbit: number;
  working: number;
  inactive: number;
  debris: number;
  rocket_bodies: number;
  starlink_on_orbit: number;
  starlink_share_of_working: number;
  total_cataloged: number;
  reentered: number;
  gp_tracked: number;
}

const tick = { fill: INK2, fontSize: 11, fontFamily: "Archivo Variable" };
const axisProps = { stroke: AXIS, tick, tickLine: false };
const compact = new Intl.NumberFormat("en", { notation: "compact" });

const EVENTS = [
  { year: 2007, label: "Fengyun-1C ASAT test" },
  { year: 2009, label: "Iridium–Cosmos collision" },
  { year: 2019, label: "First Starlink batch" },
];

function tableOf(s: Series, key: string) {
  return { columns: [key, ...s.series], rows: s.rows.map((r) => [r[key] as string, ...s.series.map((k) => Number(r[k] ?? 0))]) };
}

export default function ExplorerPage() {
  const { data, error, slow, reload } = useApi<Stats>("/api/stats");
  const [scatterCats, setScatterCats] = useState(new Set(CATEGORY_ORDER));

  const s = useMemo(() => {
    if (!data) return null;
    return {
      summary: data.summary as Summary,
      population: data.population_over_time as Series,
      launches: data.launches_by_year as Series,
      leo: data.leo_altitude as Series & { bin_km: number },
      crowding: data.orbit_crowding as Series,
      starlink: (data.starlink_growth as { rows: Row[] }).rows,
      countries: data.by_country as Series,
      operators: (data.top_operators as { rows: Row[] }).rows,
      map: data.orbit_map as { rows: { inc: number; alt: number; cat: string }[] },
    };
  }, [data]);

  if (!s) {
    return (
      <main className="page">
        <Status what="catalog statistics" slow={slow} error={error} onRetry={reload} />
      </main>
    );
  }

  const sum = s.summary;
  const pop = s.population.rows;
  const total = (r: Row) => s.population.series.reduce((a, k) => a + Number(r[k] ?? 0), 0);
  const y2000 = pop.find((r) => r.year === 2000);
  const growth = y2000 ? total(pop[pop.length - 1]) / total(y2000) : null;
  const lastLaunch = s.launches.rows[s.launches.rows.length - 1];
  const prevLaunch = s.launches.rows[s.launches.rows.length - 2];
  const launchTotal = (r: Row) => s.launches.series.reduce((a, k) => a + Number(r[k] ?? 0), 0);
  const leoPeak = [...s.leo.rows].sort((a, b) => CATEGORY_ORDER.reduce((x, k) => x + Number(b[k]), 0) - CATEGORY_ORDER.reduce((x, k) => x + Number(a[k]), 0))[0];
  const st = s.starlink[s.starlink.length - 1];
  const topCountry = s.countries.rows[0];
  const lastStack = (series: string[], i: number) => (i === series.length - 1 ? ([3, 3, 0, 0] as [number, number, number, number]) : undefined);

  return (
    <main className="page">
      <div className="page-head">
        <h1>What's up there</h1>
        <p className="muted">
          Every object the US Space Force tracks, from CelesTrak's satellite catalog. Recomputed every day after the data refresh.
        </p>
      </div>

      <div className="kpis">
        <div className="kpi">
          <div className="value">{nf.format(sum.on_orbit)}</div>
          <div className="label">tracked objects in orbit</div>
        </div>
        <div className="kpi">
          <div className="value">{nf.format(sum.working)}</div>
          <div className="label">working satellites</div>
        </div>
        <div className="kpi">
          <div className="value">{nf.format(sum.debris + sum.rocket_bodies + sum.inactive)}</div>
          <div className="label">pieces of debris, spent rocket stages and dead satellites</div>
        </div>
        <div className="kpi">
          <div className="value">{pct(sum.starlink_share_of_working)}</div>
          <div className="label">of working satellites are Starlink</div>
        </div>
      </div>

      <div className="chart-grid">
        <ChartFrame
          wide
          title={growth ? `There are ${growth.toFixed(1)} times as many objects in orbit as in 2000` : "Objects in orbit over time"}
          dek="Objects in orbit at the end of each year. Debris is dated by when it was catalogued (from its catalog number), not by its parent's launch, so breakups show up as the jumps they were."
          legend={s.population.series.map((k) => ({ label: k, color: POPULATION_COLORS[k] }))}
          table={tableOf(s.population, "year")}
        >
          <ResponsiveContainer width="100%" height={320}>
            <AreaChart data={pop} margin={{ top: 40, right: 24, left: 8, bottom: 0 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="year" {...axisProps} minTickGap={24} />
              <YAxis {...axisProps} tickFormatter={(v) => compact.format(v)} axisLine={false} width={44} />
              <Tooltip content={<ChartTooltip total />} />
              {EVENTS.map((e, i) => (
                <ReferenceLine
                  key={e.year}
                  x={e.year}
                  stroke="rgba(230,234,242,0.35)"
                  label={(props: { viewBox?: { x: number; y: number } }) => {
                    const vb = props.viewBox ?? { x: 0, y: 0 };
                    const right = i !== 0; // first label sits left of its line so close events don't collide
                    return (
                      <text x={vb.x + (right ? 5 : -5)} y={vb.y + 12 + (i === 1 ? 16 : 0)} textAnchor={right ? "start" : "end"} fill={INK2} fontSize={11}>
                        {e.label}
                      </text>
                    );
                  }}
                />
              ))}
              {s.population.series.map((k) => (
                <Area key={k} dataKey={k} name={k} stackId="1" type="monotone" fill={POPULATION_COLORS[k]} fillOpacity={0.85} stroke={SURFACE} strokeWidth={1.5} isAnimationActive={false} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          wide
          title={
            lastLaunch && prevLaunch
              ? `${launchTotal(prevLaunch)} successful orbital launches in ${prevLaunch.year}, ${launchTotal(lastLaunch)} so far in ${lastLaunch.year}`
              : "Orbital launches per year"
          }
          dek="Successful launches that reached orbit, by the country of the launch site. One launch can carry dozens of satellites."
          legend={s.launches.series.map((k) => ({ label: k, color: COUNTRY_COLORS[k] }))}
          table={tableOf(s.launches, "year")}
        >
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={s.launches.rows} margin={{ top: 8, right: 24, left: 8, bottom: 0 }} barCategoryGap={1}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="year" {...axisProps} minTickGap={24} />
              <YAxis {...axisProps} axisLine={false} width={44} />
              <Tooltip content={<ChartTooltip total />} cursor={{ fill: "rgba(230,234,242,0.06)" }} />
              {s.launches.series.map((k, i) => (
                <Bar key={k} dataKey={k} name={k} stackId="1" fill={COUNTRY_COLORS[k]} stroke={SURFACE} strokeWidth={0.5} radius={lastStack(s.launches.series, i)} isAnimationActive={false} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          wide
          title={leoPeak ? `Low Earth orbit is most crowded around ${leoPeak.altitude}–${Number(leoPeak.altitude) + s.leo.bin_km} km` : "Crowding by altitude"}
          dek={`Objects in low Earth orbit by average altitude, in ${s.leo.bin_km} km bands. The spikes are Starlink shells; the debris hump near 800 km is from the 2007 and 2009 breakups.`}
          legend={CATEGORY_ORDER.map((k) => ({ label: k, color: CATEGORY_COLORS[k] }))}
          table={tableOf({ series: CATEGORY_ORDER, rows: s.leo.rows }, "altitude")}
        >
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={s.leo.rows} margin={{ top: 8, right: 24, left: 8, bottom: 0 }} barCategoryGap={1}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="altitude" {...axisProps} minTickGap={30} tickFormatter={(v) => `${v} km`} />
              <YAxis {...axisProps} axisLine={false} width={44} tickFormatter={(v) => compact.format(v)} />
              <Tooltip content={<ChartTooltip total labelFormat={(l) => `${l}–${Number(l) + s.leo.bin_km} km`} />} cursor={{ fill: "rgba(230,234,242,0.06)" }} />
              {CATEGORY_ORDER.map((k, i) => (
                <Bar key={k} dataKey={k} name={k} stackId="1" fill={CATEGORY_COLORS[k]} stroke={SURFACE} strokeWidth={0.5} radius={lastStack(CATEGORY_ORDER, i)} isAnimationActive={false} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          title={st ? `${nf.format(st.in_orbit as number)} Starlink satellites in orbit, after ${nf.format(st.launched as number)} launched` : "Starlink"}
          dek="Cumulative Starlink satellites launched, still in orbit, and re-entered (burned up in the atmosphere), by month."
          legend={[
            { label: "In orbit", color: "#338ced", shape: "line" },
            { label: "Launched", color: "#a3adc2", shape: "line" },
            { label: "Re-entered", color: "#eb6263", shape: "line" },
          ]}
          table={{ columns: ["month", "launched", "in orbit", "re-entered"], rows: s.starlink.map((r) => [r.month as string, r.launched as number, r.in_orbit as number, r.reentered as number]) }}
        >
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={s.starlink} margin={{ top: 8, right: 70, left: 8, bottom: 0 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="month" {...axisProps} minTickGap={40} tickFormatter={(m: string) => m.slice(0, 4)} />
              <YAxis {...axisProps} axisLine={false} width={44} tickFormatter={(v) => compact.format(v)} />
              <Tooltip content={<ChartTooltip />} />
              {[
                ["launched", "Launched", "#a3adc2"],
                ["in_orbit", "In orbit", "#338ced"],
                ["reentered", "Re-entered", "#eb6263"],
              ].map(([key, name, color]) => (
                <Line key={key} dataKey={key} name={name} stroke={color} strokeWidth={2} dot={false} isAnimationActive={false}>
                  <LabelList
                    dataKey={key}
                    content={(props) => {
                      const { x, y, index, value } = props as { x: number; y: number; index: number; value: number };
                      if (index !== s.starlink.length - 1) return null;
                      return (
                        <text x={x + 6} y={y + 4} fill={INK2} fontSize={11}>
                          {compact.format(value)}
                        </text>
                      );
                    }}
                  />
                </Line>
              ))}
            </LineChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          title="Which orbits hold what"
          dek="Low Earth orbit holds almost everything. Higher orbits have fewer objects, but nothing up there ever falls back."
          legend={CATEGORY_ORDER.map((k) => ({ label: k, color: CATEGORY_COLORS[k] }))}
          table={tableOf(s.crowding, "orbit")}
        >
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={s.crowding.rows} layout="vertical" margin={{ top: 8, right: 56, left: 8, bottom: 0 }} barCategoryGap={8}>
              <CartesianGrid stroke={GRID} horizontal={false} />
              <XAxis type="number" {...axisProps} tickFormatter={(v) => compact.format(v)} />
              <YAxis type="category" dataKey="orbit" {...axisProps} axisLine={false} width={78} />
              <Tooltip content={<ChartTooltip total />} cursor={{ fill: "rgba(230,234,242,0.06)" }} />
              {CATEGORY_ORDER.map((k, i) => (
                <Bar key={k} dataKey={k} name={k} stackId="1" fill={CATEGORY_COLORS[k]} stroke={SURFACE} strokeWidth={1} radius={i === CATEGORY_ORDER.length - 1 ? [0, 3, 3, 0] : undefined} isAnimationActive={false}>
                  {i === CATEGORY_ORDER.length - 1 && <LabelList dataKey="total" position="right" fill={INK2} fontSize={11} formatter={(v) => compact.format(Number(v))} />}
                </Bar>
              ))}
            </BarChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          wide
          title="A map of low Earth orbit"
          dek="Each dot is one object (a random sample of 4,000): how tilted its orbit is against how high it flies. Starlink shells show as tight clusters near 53° and 550 km; sun-synchronous orbits stack up near 98°. Click a legend entry to show or hide a group."
          legend={[]}
          table={{
            columns: ["category", "objects in sample"],
            rows: CATEGORY_ORDER.map((k) => [k, s.map.rows.filter((r) => r.cat === k).length]),
          }}
        >
          <div className="chips" style={{ padding: "0 0 0.5rem 1rem" }}>
            {CATEGORY_ORDER.map((k) => (
              <button
                key={k}
                className="chip"
                aria-pressed={scatterCats.has(k)}
                onClick={() => {
                  const next = new Set(scatterCats);
                  if (next.has(k)) next.delete(k);
                  else next.add(k);
                  setScatterCats(next);
                }}
                style={scatterCats.has(k) ? { background: CATEGORY_COLORS[k], borderColor: CATEGORY_COLORS[k], color: "#0d1830" } : undefined}
              >
                {k === "Debris" ? "× " : "● "}
                {k}
              </button>
            ))}
          </div>
          <ResponsiveContainer width="100%" height={380}>
            <ScatterChart margin={{ top: 8, right: 24, left: 8, bottom: 12 }}>
              <CartesianGrid stroke={GRID} />
              <XAxis type="number" dataKey="inc" name="Inclination" unit="°" domain={[0, 120]} ticks={[0, 20, 40, 60, 80, 100, 120]} {...axisProps} label={{ value: "Inclination (degrees)", position: "insideBottom", offset: -8, fill: INK2, fontSize: 11 }} />
              <YAxis type="number" dataKey="alt" name="Altitude" unit=" km" domain={[150, 2000]} {...axisProps} width={64} />
              <ZAxis range={[10, 10]} />
              <Tooltip
                cursor={{ stroke: AXIS }}
                content={({ active, payload }) =>
                  active && payload?.length ? (
                    <div className="tooltip">
                      <div className="t-head">{(payload[0].payload as { cat: string }).cat}</div>
                      <div className="muted">
                        {(payload[0].payload as { inc: number }).inc}° inclination, {nf.format((payload[0].payload as { alt: number }).alt)} km
                      </div>
                    </div>
                  ) : null
                }
              />
              {/* debris first so satellites are drawn on top of it */}
              {["Debris", "Unknown", "Rocket body", "Inactive satellite", "Working satellite"].filter((k) => scatterCats.has(k)).map((k) => (
                <Scatter key={k} name={k} data={s.map.rows.filter((r) => r.cat === k)} fill={CATEGORY_COLORS[k]} fillOpacity={0.75} shape={k === "Debris" ? "cross" : "circle"} isAnimationActive={false} />
              ))}
            </ScatterChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          title={topCountry ? `${topCountry.country} owns the most objects in orbit` : "Owners"}
          dek="Objects in orbit by owner, split by type. Russia's count includes the former Soviet Union's hardware."
          legend={CATEGORY_ORDER.map((k) => ({ label: k, color: CATEGORY_COLORS[k] }))}
          table={tableOf(s.countries, "country")}
        >
          <ResponsiveContainer width="100%" height={360}>
            <BarChart data={s.countries.rows} layout="vertical" margin={{ top: 8, right: 24, left: 8, bottom: 0 }} barCategoryGap={4}>
              <CartesianGrid stroke={GRID} horizontal={false} />
              <XAxis type="number" {...axisProps} tickFormatter={(v) => compact.format(v)} />
              <YAxis type="category" dataKey="country" {...axisProps} axisLine={false} width={128} interval={0} />
              <Tooltip content={<ChartTooltip total />} cursor={{ fill: "rgba(230,234,242,0.06)" }} />
              {CATEGORY_ORDER.map((k, i) => (
                <Bar key={k} dataKey={k} name={k} stackId="1" fill={CATEGORY_COLORS[k]} stroke={SURFACE} strokeWidth={1} radius={i === CATEGORY_ORDER.length - 1 ? [0, 3, 3, 0] : undefined} isAnimationActive={false} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </ChartFrame>

        <ChartFrame
          title="Biggest satellite operators"
          dek="Working satellites by operator. Operators are worked out from satellite names and owner codes, since the catalog has no operator field."
          table={{ columns: ["operator", "working satellites"], rows: s.operators.map((r) => [r.operator as string, r.working as number]) }}
        >
          <ResponsiveContainer width="100%" height={360}>
            <BarChart data={s.operators} layout="vertical" margin={{ top: 8, right: 56, left: 8, bottom: 0 }} barCategoryGap={4}>
              <CartesianGrid stroke={GRID} horizontal={false} />
              <XAxis type="number" scale="log" domain={[1, "auto"]} allowDataOverflow {...axisProps} tickFormatter={(v) => compact.format(v)} />
              <YAxis type="category" dataKey="operator" {...axisProps} axisLine={false} width={150} interval={0} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(230,234,242,0.06)" }} />
              <Bar dataKey="working" name="Working satellites" fill="#338ced" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                <LabelList dataKey="working" position="right" fill={INK2} fontSize={11} formatter={(v) => nf.format(Number(v))} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartFrame>
      </div>

      <p className="small faint" style={{ marginTop: "2.5rem" }}>
        {nf.format(sum.total_cataloged)} objects catalogued since 1957, {nf.format(sum.reentered)} of them have re-entered.{" "}
        {nf.format(sum.gp_tracked)} have public orbit data on the globe. Data: CelesTrak SATCAT. Statistics computed{" "}
        {data?.computed_at ? new Date(data.computed_at).toLocaleString() : ""}.
      </p>
    </main>
  );
}
