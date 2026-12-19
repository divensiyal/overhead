import { useState, type ReactNode } from "react";

export interface LegendItem {
  label: string;
  color: string;
  shape?: "dot" | "line" | "cross";
}

interface Props {
  title: string;
  dek?: string;
  legend?: LegendItem[];
  table: { columns: string[]; rows: (string | number)[][] };
  wide?: boolean;
  children: ReactNode;
}

/** A chart with its headline, legend, and a table view of the same numbers. */
export default function ChartFrame({ title, dek, legend, table, wide, children }: Props) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className={`chart-block${wide ? " wide" : ""}`}>
      <h2>{title}</h2>
      {dek && <p className="dek">{dek}</p>}
      <div className="chart-tools">
        <div className="chart-legend">
          {legend?.map((l) => (
            <span key={l.label}>
              {l.shape === "line" ? (
                <span style={{ width: 14, height: 2, background: l.color, display: "inline-block" }} />
              ) : l.shape === "cross" ? (
                <span style={{ color: l.color, fontWeight: 800, lineHeight: 1 }}>×</span>
              ) : (
                <span className="swatch" style={{ background: l.color }} />
              )}
              {l.label}
            </span>
          ))}
        </div>
        <button className="link-btn" onClick={() => setAsTable(!asTable)} aria-pressed={asTable}>
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>
      {asTable ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                {table.columns.map((c, i) => (
                  <th key={c} className={i ? "num" : undefined}>
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((r, i) => (
                <tr key={i}>
                  {r.map((v, j) => (
                    <td key={j} className={j ? "num" : undefined}>
                      {typeof v === "number" ? v.toLocaleString() : v}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="chart-surface">{children}</div>
      )}
    </section>
  );
}

interface TipProps {
  active?: boolean;
  label?: string | number;
  payload?: { name: string; value: number; color?: string; fill?: string; stroke?: string; dataKey?: string }[];
  labelFormat?: (l: string | number) => string;
  total?: boolean;
}

export function ChartTooltip({ active, payload, label, labelFormat, total }: TipProps) {
  if (!active || !payload?.length) return null;
  const sum = payload.reduce((s, p) => s + (Number(p.value) || 0), 0);
  return (
    <div className="tooltip">
      <div className="t-head">{labelFormat ? labelFormat(label ?? "") : label}</div>
      {[...payload].reverse().map((p) => (
        <div className="t-row" key={p.name}>
          <span className="swatch" style={{ background: p.color ?? p.fill ?? p.stroke }} />
          <span className="muted">{p.name}</span>
          <span>{Number(p.value).toLocaleString()}</span>
        </div>
      ))}
      {total && payload.length > 1 && (
        <div className="t-row" style={{ marginTop: 4, borderTop: "1px solid var(--hairline)", paddingTop: 4 }}>
          <span />
          <span className="muted">Total</span>
          <span>{sum.toLocaleString()}</span>
        </div>
      )}
    </div>
  );
}
