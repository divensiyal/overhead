import type { Pass } from "../lib/api";
import { compass, timeLocal } from "../lib/format";

/**
 * Polar plot of one pass as seen from the ground: the centre is straight
 * up (zenith), the outer ring is the horizon, north is at the top. Amber
 * solid line = visible (sunlit against a dark sky); dashed grey = not visible.
 */
export default function SkyPlot({ pass, size = 320 }: { pass: Pass; size?: number }) {
  const c = size / 2;
  const R = c - 26;
  const xy = (az: number, el: number) => {
    const r = (R * (90 - Math.max(0, el))) / 90;
    const a = (az * Math.PI) / 180;
    return [c + r * Math.sin(a), c - r * Math.cos(a)] as const;
  };

  // Split the path into runs of the same visibility so each run is one polyline.
  const runs: { visible: boolean; pts: (readonly [number, number])[] }[] = [];
  for (const [az, el, vis] of pass.path) {
    const p = xy(az, el);
    const last = runs[runs.length - 1];
    if (!last || last.visible !== vis) {
      const prev = last?.pts[last.pts.length - 1];
      runs.push({ visible: vis, pts: prev ? [prev, p] : [p] });
    } else last.pts.push(p);
  }
  const first = pass.path[0];
  const lastPt = pass.path[pass.path.length - 1];
  const prevPt = pass.path[pass.path.length - 2] ?? first;
  const [sx, sy] = xy(first[0], first[1]);
  const [ex, ey] = xy(lastPt[0], lastPt[1]);
  const [px, py] = xy(prevPt[0], prevPt[1]);
  const angle = (Math.atan2(ey - py, ex - px) * 180) / Math.PI;
  const [kx, ky] = xy(pass.peak_azimuth, pass.peak_elevation);

  const label = `Sky path of ${pass.name}: rises in the ${compass(pass.rise_azimuth)} at ${timeLocal(pass.rise)}, highest ${Math.round(
    pass.peak_elevation,
  )} degrees in the ${compass(pass.peak_azimuth)}, sets in the ${compass(pass.set_azimuth)}.`;

  return (
    <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label}>
      <circle cx={c} cy={c} r={R} fill="#0f1a33" stroke="rgba(230,234,242,0.25)" />
      {[30, 60].map((el) => (
        <circle key={el} cx={c} cy={c} r={(R * (90 - el)) / 90} fill="none" stroke="rgba(230,234,242,0.10)" />
      ))}
      <line x1={c - R} y1={c} x2={c + R} y2={c} stroke="rgba(230,234,242,0.08)" />
      <line x1={c} y1={c - R} x2={c} y2={c + R} stroke="rgba(230,234,242,0.08)" />
      <text x={c + 4} y={c - (R * 60) / 90 + 12} className="sky-tick">
        30°
      </text>
      <text x={c + 4} y={c - (R * 30) / 90 + 12} className="sky-tick">
        60°
      </text>
      {[
        ["N", c, c - R - 9],
        ["E", c + R + 12, c + 4],
        ["S", c, c + R + 18],
        ["W", c - R - 12, c + 4],
      ].map(([t, x, y]) => (
        <text key={t as string} x={x as number} y={y as number} textAnchor="middle" className="sky-dir">
          {t}
        </text>
      ))}

      {runs.map((run, i) => (
        <polyline
          key={i}
          points={run.pts.map((p) => p.join(",")).join(" ")}
          fill="none"
          stroke={run.visible ? "#f4b942" : "#7e879e"}
          strokeWidth={run.visible ? 3 : 2}
          strokeDasharray={run.visible ? undefined : "4 4"}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ))}
      <circle cx={sx} cy={sy} r={4} fill="#e6eaf2" />
      <text x={sx} y={sy - 8} textAnchor="middle" className="sky-time">
        {timeLocal(pass.rise)}
      </text>
      <g transform={`translate(${ex},${ey}) rotate(${angle})`}>
        <path d="M -9 -5 L 0 0 L -9 5" fill="none" stroke="#e6eaf2" strokeWidth={2} strokeLinecap="round" />
      </g>
      <text x={ex} y={ey + 16} textAnchor="middle" className="sky-time">
        {timeLocal(pass.set)}
      </text>
      <circle cx={kx} cy={ky} r={3.5} fill="#0d1830" stroke="#e6eaf2" strokeWidth={1.5} />
      <text x={kx + 8} y={ky - 6} className="sky-time">
        {Math.round(pass.peak_elevation)}°
      </text>
      <style>{`
        .sky-dir { fill: #e6eaf2; font: 700 13px var(--font); }
        .sky-tick { fill: #7e879e; font: 10px var(--font); }
        .sky-time { fill: #a3adc2; font: 600 11px var(--font); font-stretch: 75%; }
      `}</style>
    </svg>
  );
}
