import type { Pass, TwilightSegment } from "../lib/api";
import { timeLocal } from "../lib/format";

const PHASE_COLOR: Record<string, string> = {
  day: "var(--sky-day)",
  civil: "var(--sky-civil)",
  nautical: "var(--sky-nautical)",
  astronomical: "var(--sky-astro)",
  night: "var(--sky-night)",
};
const PHASE_LABEL: Record<string, string> = {
  day: "Day",
  civil: "Civil twilight (too bright)",
  nautical: "Nautical twilight",
  astronomical: "Astronomical twilight",
  night: "Night",
};

interface Props {
  start: string;
  hours: number;
  twilight: TwilightSegment[];
  passes: Pass[];
  selectedKey: string | null;
  onSelect: (p: Pass) => void;
}

export const passKey = (p: Pass) => `${p.norad_id}-${p.rise}`;

/**
 * The next 24 hours as a strip coloured by how dark the sky is. Each amber
 * mark is a visible pass, placed at its time and raised by how high it gets.
 * It shows at a glance why satellites are seen at dusk and dawn: that's
 * when the sky is already dark but satellites overhead are still sunlit.
 */
export default function NightBand({ start, hours, twilight, passes, selectedKey, onSelect }: Props) {
  const t0 = new Date(start).getTime();
  const span = hours * 3600_000;
  const x = (iso: string) => Math.min(100, Math.max(0, ((new Date(iso).getTime() - t0) / span) * 100));
  const ticks: number[] = [];
  const firstTick = Math.ceil(t0 / 10_800_000) * 10_800_000;
  for (let t = firstTick; t < t0 + span * 0.96; t += 10_800_000) ticks.push(t); // skip a label that would clip at the edge
  const now = ((Date.now() - t0) / span) * 100;

  return (
    <div>
      <div className="night-band" role="group" aria-label="Sky darkness over the next 24 hours with visible passes">
        {twilight.map((s, i) => (
          <div key={i} className="seg" style={{ left: `${x(s.start)}%`, width: `${x(s.end) - x(s.start)}%`, background: PHASE_COLOR[s.phase] }} title={PHASE_LABEL[s.phase]} />
        ))}
        {ticks.map((t) => (
          <div key={t}>
            <div className="tickline" style={{ left: `${((t - t0) / span) * 100}%` }} />
            <span className="tick data" style={{ left: `${((t - t0) / span) * 100}%` }}>
              {new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </span>
          </div>
        ))}
        {now >= 0 && now <= 100 && <div className="now-line" style={{ left: `${now}%` }} title="Now" />}
        {passes.map((p) => {
          const left = x(p.visible_start ?? p.rise);
          const width = Math.max(0.4, x(p.visible_end ?? p.set) - left);
          const top = 62 - ((p.visible_peak_elevation ?? p.peak_elevation) / 90) * 52;
          return (
            <button
              key={passKey(p)}
              className="pass-mark"
              style={{ left: `${left}%`, width: `${width}%`, top: `${top}%` }}
              aria-pressed={selectedKey === passKey(p)}
              aria-label={`${p.name} visible at ${timeLocal(p.visible_start ?? p.rise)}, up to ${Math.round(p.visible_peak_elevation ?? p.peak_elevation)} degrees high`}
              title={`${p.name}, ${timeLocal(p.visible_start ?? p.rise)}`}
              onClick={() => onSelect(p)}
            />
          );
        })}
      </div>
      <div className="band-legend">
        {(["day", "civil", "nautical", "astronomical", "night"] as const).map((k) => (
          <span key={k} style={{ ["--c" as string]: PHASE_COLOR[k] }}>
            {PHASE_LABEL[k]}
          </span>
        ))}
        <span style={{ ["--c" as string]: "var(--sunlit)" }}>Visible pass (higher = higher in the sky)</span>
      </div>
    </div>
  );
}
