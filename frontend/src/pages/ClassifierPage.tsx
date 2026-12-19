import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ErrorBar, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import ChartFrame from "../components/ChartFrame";
import Status from "../components/Status";
import { api, type Example, type Prediction } from "../lib/api";
import { AXIS, CLASS_COLORS, GRID, INK2 } from "../lib/colors";
import { nf, pct } from "../lib/format";
import { useApi } from "../lib/useApi";

const LABEL: Record<string, string> = {
  working_satellite: "Working satellite",
  rocket_body: "Rocket body",
  debris: "Debris",
};
const PLURAL: Record<string, string> = {
  working_satellite: "working satellites",
  rocket_body: "rocket bodies",
  debris: "debris pieces",
};
const CLASS_ORDER = ["working_satellite", "rocket_body", "debris"];
const MODEL_ORDER = ["majority_class", "logistic_regression", "gradient_boosting"];
const MODEL_LABEL: Record<string, string> = {
  majority_class: "Always guess the most common class",
  logistic_regression: "Logistic regression",
  gradient_boosting: "Gradient-boosted trees (used)",
};
const FEATURE_LABEL: Record<string, string> = {
  inclination: "Inclination",
  apogee_km: "Apogee",
  perigee_km: "Perigee",
  period_min: "Period",
  eccentricity: "Eccentricity",
  mean_altitude_km: "Mean altitude",
  size_code: "Radar size",
};

interface ClassMetrics {
  n: number;
  accuracy: number;
  balanced_accuracy: number;
  macro_f1: number;
  per_class: Record<string, { precision: number; recall: number; "f1-score": number; support: number }>;
  confusion_matrix: { labels: string[]; counts: number[][] };
}
interface Metrics {
  version: string;
  trained_at: string;
  data: { n_labelled: number; class_counts: Record<string, number>; n_launch_groups: number; size_missing_rate: number; starlink_share_of_working: number; test_size: number };
  model_comparison: Record<string, ClassMetrics>;
  cross_validation: { folds: number; macro_f1_mean: number; macro_f1_std: number };
  random_split: ClassMetrics;
  test_without_starlink: ClassMetrics | null;
  temporal_holdout: (ClassMetrics & { cutoff: string }) | null;
  permutation_importance: { feature: string; importance: number; std: number }[];
  inactive_satellites_predicted_as: Record<string, number>;
  unknown_objects_predicted_as: Record<string, number>;
  unknown_examples: { norad_id: number; name: string; predicted: string; confidence: number }[];
}

const f2 = (x: number) => x.toFixed(3);

function ConfusionMatrix({ cm }: { cm: ClassMetrics["confusion_matrix"] }) {
  const n = cm.labels.length;
  return (
    <div className="cm" style={{ gridTemplateColumns: `8.5rem repeat(${n}, 1fr)` }} role="table" aria-label="Confusion matrix: rows are the true class, columns the predicted class">
      <div className="head" role="columnheader" />
      {cm.labels.map((l) => (
        <div key={l} className="head" role="columnheader">
          predicted {LABEL[l].toLowerCase()}
        </div>
      ))}
      {cm.counts.map((row, i) => {
        const total = row.reduce((a, b) => a + b, 0) || 1;
        return [
          <div key={`h${i}`} className="head" style={{ textAlign: "right" }} role="rowheader">
            actually {LABEL[cm.labels[i]].toLowerCase()}
          </div>,
          ...row.map((v, j) => {
            const share = v / total;
            // One-hue sequential ramp (blue) for magnitude; diagonal = correct.
            const bg = `rgba(51,140,237,${0.08 + share * 0.82})`;
            return (
              <div key={`${i}-${j}`} className="cell" style={{ background: bg, color: share > 0.55 ? "#fff" : "var(--ink)" }} role="cell" title={`${nf.format(v)} objects`}>
                {pct(share, share < 0.1 && share > 0 ? 1 : 0)}
                <div className="small" style={{ opacity: 0.75 }}>
                  {nf.format(v)}
                </div>
              </div>
            );
          }),
        ];
      })}
    </div>
  );
}

export default function ClassifierPage() {
  const [params] = useSearchParams();
  const metrics = useApi<Metrics>("/api/ml/metrics");
  const examples = useApi<{ examples: Example[] }>("/api/ml/examples");
  const [form, setForm] = useState({ inclination: "51.6", apogee: "420", perigee: "415", size: "large" });
  const [result, setResult] = useState<Prediction | null>(null);
  const [truth, setTruth] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async (f = form, catalogTruth: string | null = null) => {
    setBusy(true);
    setErr(null);
    try {
      const body = {
        inclination: Number(f.inclination),
        apogee_km: Number(f.apogee),
        perigee_km: Number(f.perigee),
        size: f.size || null,
      };
      setResult(await api<Prediction>("/api/ml/predict", { method: "POST", body: JSON.stringify(body) }));
      setTruth(catalogTruth);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const loadObject = async (id: number) => {
    try {
      const o = await api<{ inputs: { inclination: number; apogee_km: number; perigee_km: number; size: string | null }; catalog_category: string; name: string }>(`/api/ml/objects/${id}`);
      const f = { inclination: String(o.inputs.inclination), apogee: String(o.inputs.apogee_km), perigee: String(o.inputs.perigee_km), size: o.inputs.size ?? "" };
      setForm(f);
      run(f, `${o.name}: ${o.catalog_category.toLowerCase()} in the catalog`);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  useEffect(() => {
    const id = Number(params.get("norad"));
    if (id) loadObject(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const m = metrics.data;
  const gb = m?.model_comparison.gradient_boosting;

  return (
    <main className="page">
      <div className="page-head">
        <h1>Working satellite, rocket body or debris?</h1>
        <p className="muted">
          A gradient-boosted tree model guesses what an object is from only its orbit and its radar size. No names, owners or dates.
          It's retrained every day on the whole catalog. Below the form is an honest account of how well it does, and where it fails.
        </p>
      </div>

      <div className="clf-grid">
        <form
          className="panel clf-form"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <div className="row2">
            <label className="field">
              <span>Inclination (°)</span>
              <input className="input data" inputMode="decimal" value={form.inclination} onChange={(e) => setForm({ ...form, inclination: e.target.value })} />
            </label>
            <label className="field">
              <span>Radar size</span>
              <select className="input" value={form.size} onChange={(e) => setForm({ ...form, size: e.target.value })}>
                <option value="small">Small (under 0.1 m²)</option>
                <option value="medium">Medium (0.1–1 m²)</option>
                <option value="large">Large (over 1 m²)</option>
                <option value="">Unknown</option>
              </select>
            </label>
          </div>
          <div className="row2">
            <label className="field">
              <span>Apogee, highest point (km)</span>
              <input className="input data" inputMode="decimal" value={form.apogee} onChange={(e) => setForm({ ...form, apogee: e.target.value })} />
            </label>
            <label className="field">
              <span>Perigee, lowest point (km)</span>
              <input className="input data" inputMode="decimal" value={form.perigee} onChange={(e) => setForm({ ...form, perigee: e.target.value })} />
            </label>
          </div>
          <button className="btn primary" type="submit" disabled={busy} style={{ justifySelf: "start" }}>
            {busy ? "Classifying…" : "Classify"}
          </button>
          {examples.data && examples.data.examples.length > 0 && (
            <div>
              <p className="small muted" style={{ marginBottom: "0.4rem" }}>
                Or try a real object from the catalog:
              </p>
              <div className="examples">
                {examples.data.examples.map((ex) => (
                  <button type="button" key={ex.norad_id} className="chip" onClick={() => loadObject(ex.norad_id)} title={ex.name}>
                    {ex.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </form>

        <div className="panel result" aria-live="polite">
          {err && <p className="notice error">{err}</p>}
          {result ? (
            <>
              <p className="small muted">The model thinks this is</p>
              <p className="verdict">{result.label}</p>
              {Object.entries(result.probabilities)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <div className="prob" key={k}>
                    <span className="small">{LABEL[k]}</span>
                    <span className="bar">
                      <span style={{ width: `${v * 100}%`, background: CLASS_COLORS[k] }} />
                    </span>
                    <span className="small data" style={{ textAlign: "right" }}>
                      {pct(v, 1)}
                    </span>
                  </div>
                ))}
              {truth && <p className="small muted" style={{ marginTop: "0.75rem" }}>{truth}.</p>}
              {result.features && (
                <p className="small faint" style={{ marginTop: "0.5rem" }}>
                  Derived: period {result.features.period_min?.toFixed(1)} min, eccentricity {result.features.eccentricity?.toFixed(4)}.
                </p>
              )}
            </>
          ) : (
            !err && <p className="muted">Enter an orbit, or pick one of the real objects, to see what the model thinks it is.</p>
          )}
        </div>
      </div>

      <section className="section">
        <h2>How good is it, honestly?</h2>
        {!m ? (
          <div style={{ marginTop: "1rem" }}>
            <Status what="the evaluation report" slow={metrics.slow} error={metrics.error} onRetry={metrics.reload} />
          </div>
        ) : (
          <div style={{ display: "grid", gap: "2.25rem", marginTop: "1rem" }}>
            <div className="prose muted">
              <p>
                Trained on {nf.format(m.data.n_labelled)} objects in orbit whose type is known:{" "}
                {CLASS_ORDER.map((k) => `${nf.format(m.data.class_counts[k] ?? 0)} ${PLURAL[k]}`).join(", ")}
                . Tested on {nf.format(m.data.test_size)} objects from launches the model never saw in training.
              </p>
              <p>
                Why split by launch: one launch puts dozens of near-identical objects into the same orbit (a batch of Starlinks, or
                thousands of fragments from one breakup). Splitting randomly would put siblings in both training and test sets, so the
                model would just recognise them. All {nf.format(m.data.n_launch_groups)} launches are kept whole on one side.
              </p>
            </div>

            <div className="callouts">
              <div className="callout">
                <div className="big">{gb ? f2(gb.macro_f1) : "–"}</div>
                <p className="small muted">
                  Macro-F1 on unseen launches (1.0 is perfect). Cross-validated: {f2(m.cross_validation.macro_f1_mean)} ±{" "}
                  {f2(m.cross_validation.macro_f1_std)} over {m.cross_validation.folds} folds.
                </p>
              </div>
              <div className="callout">
                <div className="big">{f2(m.random_split.macro_f1)}</div>
                <p className="small muted">
                  What a random split would have reported. The difference (
                  {gb ? (m.random_split.macro_f1 - gb.macro_f1 >= 0 ? "+" : "") + (m.random_split.macro_f1 - gb.macro_f1).toFixed(3) : ""}) is how much
                  sibling objects on both sides of the split inflate the score.
                </p>
              </div>
              <div className="callout">
                <div className="big">{m.test_without_starlink ? f2(m.test_without_starlink.macro_f1) : "–"}</div>
                <p className="small muted">
                  Same test set with Starlink removed. Starlink is {pct(m.data.starlink_share_of_working)} of working satellites and easy to
                  recognise, so it flatters the headline number.
                </p>
              </div>
            </div>

            <div>
              <h3>Compared with simpler approaches</h3>
              <table className="data-table metric-table" style={{ marginTop: "0.6rem" }}>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th className="num">Macro-F1</th>
                    <th className="num">Balanced accuracy</th>
                    <th className="num">Accuracy</th>
                  </tr>
                </thead>
                <tbody>
                  {MODEL_ORDER.filter((k) => m.model_comparison[k]).map((k) => [k, m.model_comparison[k]] as const).map(([k, v]) => (
                    <tr key={k}>
                      <td>{MODEL_LABEL[k] ?? k}</td>
                      <td className={`num${k === "gradient_boosting" ? " best" : ""}`}>{f2(v.macro_f1)}</td>
                      <td className="num">{f2(v.balanced_accuracy)}</td>
                      <td className="num">{f2(v.accuracy)}</td>
                    </tr>
                  ))}
                  {m.temporal_holdout && (
                    <tr>
                      <td>Gradient-boosted trees, trained before {m.temporal_holdout.cutoff}, tested on objects catalogued since</td>
                      <td className="num">{f2(m.temporal_holdout.macro_f1)}</td>
                      <td className="num">{f2(m.temporal_holdout.balanced_accuracy)}</td>
                      <td className="num">{f2(m.temporal_holdout.accuracy)}</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {gb && (
              <div className="clf-grid">
                <div>
                  <h3>Where it gets confused</h3>
                  <p className="small muted" style={{ margin: "0.35rem 0 0.75rem" }}>
                    Each row is what objects really are; each column what the model said. Percentages are per row.
                  </p>
                  <ConfusionMatrix cm={gb.confusion_matrix} />
                </div>
                <div>
                  <h3>Per class</h3>
                  <table className="data-table" style={{ marginTop: "0.6rem" }}>
                    <thead>
                      <tr>
                        <th>Class</th>
                        <th className="num">Precision</th>
                        <th className="num">Recall</th>
                        <th className="num">F1</th>
                        <th className="num">Test objects</th>
                      </tr>
                    </thead>
                    <tbody>
                      {CLASS_ORDER.map((k) => [k, gb.per_class[k]] as const).map(([k, v]) => (
                        <tr key={k}>
                          <td>{LABEL[k]}</td>
                          <td className="num">{f2(v.precision)}</td>
                          <td className="num">{f2(v.recall)}</td>
                          <td className="num">{f2(v["f1-score"])}</td>
                          <td className="num">{nf.format(v.support)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="small muted" style={{ marginTop: "0.6rem" }}>
                    Precision: when it says "debris", how often it's right. Recall: of all real debris, how much it finds.
                  </p>
                </div>
              </div>
            )}

            <ChartFrame
              title="What the model relies on"
              dek="How much the macro-F1 score drops when one input is shuffled randomly (permutation importance on the test set). Bigger drop, more important. Whiskers show the spread over 5 shuffles."
              table={{ columns: ["feature", "drop in macro-F1"], rows: m.permutation_importance.map((p) => [FEATURE_LABEL[p.feature] ?? p.feature, Number(p.importance.toFixed(4))]) }}
            >
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={m.permutation_importance.map((p) => ({ ...p, name: FEATURE_LABEL[p.feature] ?? p.feature }))} layout="vertical" margin={{ top: 8, right: 56, left: 8, bottom: 0 }} barCategoryGap={6}>
                  <CartesianGrid stroke={GRID} horizontal={false} />
                  <XAxis type="number" domain={[(lo: number) => Math.min(0, lo), (hi: number) => hi * 1.12]} tickFormatter={(v) => Number(v).toFixed(2)} stroke={AXIS} tick={{ fill: INK2, fontSize: 11 }} tickLine={false} />
                  <YAxis type="category" dataKey="name" stroke={AXIS} tick={{ fill: INK2, fontSize: 11 }} tickLine={false} axisLine={false} width={110} />
                  <Tooltip
                    cursor={{ fill: "rgba(230,234,242,0.06)" }}
                    content={({ active, payload }) =>
                      active && payload?.length ? (
                        <div className="tooltip">
                          <div className="t-head">{(payload[0].payload as { name: string }).name}</div>
                          <div className="muted">
                            drop {(payload[0].payload as { importance: number }).importance.toFixed(4)} ±{" "}
                            {(payload[0].payload as { std: number }).std.toFixed(4)}
                          </div>
                        </div>
                      ) : null
                    }
                  />
                  <Bar dataKey="importance" fill="#338ced" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                    <ErrorBar dataKey="std" width={4} stroke={INK2} direction="x" />
                    <LabelList dataKey="importance" position="right" offset={16} fill={INK2} fontSize={11} formatter={(v) => Number(v).toFixed(3)} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </ChartFrame>

            <div className="prose">
              <h3>What it can't do</h3>
              <ul className="muted">
                <li>
                  <strong style={{ color: "var(--ink)" }}>It can't tell a dead satellite from a live one.</strong> Whether a satellite works is about
                  radio contact, not its orbit, so dead satellites were left out of training. Asked about the{" "}
                  {nf.format(Object.values(m.inactive_satellites_predicted_as).reduce((a, b) => a + b, 0))} dead satellites in orbit, it calls{" "}
                  {pct(
                    (m.inactive_satellites_predicted_as.working_satellite ?? 0) /
                      Math.max(1, Object.values(m.inactive_satellites_predicted_as).reduce((a, b) => a + b, 0)),
                  )}{" "}
                  of them working satellites: they still sit in orbits where satellites live.
                </li>
                <li>
                  <strong style={{ color: "var(--ink)" }}>Radar size is often missing.</strong> {pct(m.data.size_missing_rate)} of training objects
                  have no published size; the model handles that, but it has less to go on.
                </li>
                <li>
                  <strong style={{ color: "var(--ink)" }}>It learns today's patterns.</strong> New constellations at new altitudes look unfamiliar
                  until the daily retraining catches up. The time-based test in the table above measures exactly that.
                </li>
              </ul>
            </div>

            {m.unknown_examples.length > 0 && (
              <div>
                <h3>Guesses for objects the catalog lists as unknown</h3>
                <p className="small muted" style={{ margin: "0.35rem 0 0.75rem" }}>
                  These have no official type. The model's most confident guesses; treat them as hypotheses, not answers.
                </p>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Object</th>
                        <th>Guess</th>
                        <th className="num">Confidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {m.unknown_examples.slice(0, 15).map((u) => (
                        <tr key={u.norad_id}>
                          <td>
                            <Link to={`/?id=${u.norad_id}`}>{u.name}</Link> <span className="faint">{u.norad_id}</span>
                          </td>
                          <td>{LABEL[u.predicted]}</td>
                          <td className="num">{pct(u.confidence)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <p className="small faint">
              Model version {m.version}, trained {new Date(m.trained_at).toLocaleString()}.
            </p>
          </div>
        )}
      </section>
    </main>
  );
}
