interface Props {
  time: number;
  speed: number;
  isLive: boolean;
  setSpeed: (s: number) => void;
  goLive: () => void;
}

const SPEEDS = [
  { v: 0, label: "Pause" },
  { v: 1, label: "1×" },
  { v: 60, label: "60×" },
  { v: 600, label: "600×" },
];

export default function TimeControl({ time, speed, isLive, setSpeed, goLive }: Props) {
  const d = new Date(time || Date.now());
  return (
    <div className="panel time-control" role="group" aria-label="Simulation time">
      <div className="time-read">
        <span className="data time-big">
          {d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
        </span>
        <span className="small muted">
          {isLive ? (
            <>
              <span className="live-dot" aria-hidden="true" /> Live
            </>
          ) : (
            d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })
          )}
        </span>
      </div>
      <div className="speed-buttons">
        {SPEEDS.map((s) => (
          <button key={s.v} className="btn" aria-pressed={speed === s.v} onClick={() => setSpeed(s.v)}>
            {s.label}
          </button>
        ))}
        <button className="btn" onClick={goLive} disabled={isLive}>
          Now
        </button>
      </div>
    </div>
  );
}
