import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import NightBand, { passKey } from "../components/NightBand";
import SkyPlot from "../components/SkyPlot";
import Status from "../components/Status";
import type { BrightObject, Pass, PassesResponse, VisibleResponse } from "../lib/api";
import { compass, dayLocal, duration, timeLocal, untilText } from "../lib/format";
import { downloadIcs } from "../lib/ics";
import {
  addReminder,
  ensurePermission,
  loadReminders,
  notificationsSupported,
  removeReminder,
  scheduleAll,
  type Reminder,
} from "../lib/reminders";
import { useApi } from "../lib/useApi";

interface Loc {
  lat: number;
  lon: number;
  label?: string;
}
const LOC_KEY = "overhead.location";
const round2 = (x: number) => Math.round(x * 100) / 100;

function loadLoc(): Loc | null {
  try {
    return JSON.parse(localStorage.getItem(LOC_KEY) ?? "null");
  } catch {
    return null;
  }
}

function visibleFor(p: Pass): string {
  if (!p.visible) return duration(p.duration_s);
  const s = (new Date(p.visible_end!).getTime() - new Date(p.visible_start!).getTime()) / 1000;
  return s < 10 ? "under 10 s" : duration(s);
}

const LIST_CAP = 12;

function PassRow({ p, selected, onSelect, showName }: { p: Pass; selected: boolean; onSelect: () => void; showName: boolean }) {
  const start = p.visible_start ?? p.rise;
  return (
    <li
      className="pass-row"
      aria-selected={selected}
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect()}
    >
      <span className="when">
        <strong className="data">{timeLocal(start)}</strong>
        <span className="small muted">{dayLocal(start)}</span>
      </span>
      <span className="name">
        {showName ? p.name : `${Math.round(p.peak_elevation)}° high`}
        <span className="small muted" style={{ display: "block", fontWeight: 400 }}>
          {untilText(start)}
        </span>
      </span>
      <span className="dir small data">
        {compass(p.rise_azimuth)} to {compass(p.set_azimuth)}
      </span>
      <span className="dur small data muted">{visibleFor(p)}</span>
      <span className={`pill ${p.visible ? "visible" : "hidden"}`}>{p.visible ? "Visible" : "Not visible"}</span>
    </li>
  );
}

export default function PassesPage() {
  const [params, setParams] = useSearchParams();
  const [loc, setLoc] = useState<Loc | null>(loadLoc);
  const [latText, setLatText] = useState(loc ? String(loc.lat) : "");
  const [lonText, setLonText] = useState(loc ? String(loc.lon) : "");
  const [geoError, setGeoError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const norad = Number(params.get("norad") ?? 25544) || 25544;

  const bright = useApi<{ objects: BrightObject[] }>("/api/passes/bright");
  const q = loc ? `lat=${loc.lat}&lon=${loc.lon}` : null;
  const visible = useApi<VisibleResponse>(q ? `/api/passes/visible?${q}&hours=24` : null);
  const single = useApi<PassesResponse>(q ? `/api/passes?${q}&norad_id=${norad}&days=5` : null);

  const [selected, setSelected] = useState<Pass | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [reminders, setReminders] = useState<Reminder[]>(loadReminders);
  const [lead, setLead] = useState(10);
  const [perm, setPerm] = useState<NotificationPermission | "unsupported">(
    notificationsSupported() ? Notification.permission : "unsupported",
  );

  useEffect(() => scheduleAll(), []);
  useEffect(() => {
    // Default the sky plot to the next visible pass, else the next pass of the chosen object.
    if (selected) return;
    const first = visible.data?.passes[0] ?? single.data?.passes.find((p) => p.visible) ?? single.data?.passes[0];
    if (first) setSelected(first);
  }, [visible.data, single.data, selected]);

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setGeoError("This browser can't share its location. Type your coordinates instead.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const next = { lat: round2(pos.coords.latitude), lon: round2(pos.coords.longitude) };
        setLatText(String(next.lat));
        setLonText(String(next.lon));
        saveLoc(next);
        setLocating(false);
      },
      (err) => {
        setLocating(false);
        setGeoError(
          err.code === err.PERMISSION_DENIED
            ? "Location access was blocked. Allow it in your browser settings, or type your coordinates."
            : "Couldn't get your location. Type your coordinates instead.",
        );
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 },
    );
  };
  const saveLoc = (next: Loc) => {
    setGeoError(null);
    setSelected(null);
    setLoc(next);
    try {
      localStorage.setItem(LOC_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  };
  const applyTyped = () => {
    const lat = Number(latText);
    const lon = Number(lonText);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
      setGeoError("Latitude must be between -90 and 90, longitude between -180 and 180.");
      return;
    }
    saveLoc({ lat: round2(lat), lon: round2(lon) });
  };

  const remind = async (p: Pass) => {
    const result = await ensurePermission();
    setPerm(notificationsSupported() ? result : "unsupported");
    setReminders(addReminder(p, lead));
  };
  const hasReminder = (p: Pass) => reminders.some((r) => r.key === `${p.norad_id}-${p.visible_start ?? p.rise}`);

  const objects = useMemo(() => {
    const list = bright.data?.objects ?? [];
    return [...list].sort((a, b) => (a.norad_id === 25544 ? -1 : b.norad_id === 25544 ? 1 : a.name.localeCompare(b.name)));
  }, [bright.data]);

  return (
    <main className="page">
      <div className="page-head">
        <h1>When can I see it?</h1>
        <p className="muted">
          Satellites shine by reflecting sunlight. You can see one when it's above your horizon and still in sunlight, while your
          own sky is already dark. That happens for an hour or two after sunset and before sunrise.
        </p>
      </div>

      <div className="location-bar">
        <button className="btn primary" onClick={useMyLocation} disabled={locating}>
          {locating ? "Finding you…" : "Use my location"}
        </button>
        <label className="field">
          <span>Latitude</span>
          <input className="input data" inputMode="decimal" value={latText} onChange={(e) => setLatText(e.target.value)} placeholder="12.97" />
        </label>
        <label className="field">
          <span>Longitude</span>
          <input className="input data" inputMode="decimal" value={lonText} onChange={(e) => setLonText(e.target.value)} placeholder="77.59" />
        </label>
        <button className="btn" onClick={applyTyped}>
          Show passes here
        </button>
        <p className="small faint" style={{ flexBasis: "100%" }}>
          Your location is rounded to about 1 km before it's sent, and only stored in this browser.
        </p>
        {geoError && (
          <p className="notice error small" style={{ flexBasis: "100%" }} role="alert">
            {geoError}
          </p>
        )}
      </div>

      {!loc ? (
        <div className="notice">
          <p>Share your location or type your coordinates to see passes over you.</p>
        </div>
      ) : (
        <div className="passes-grid">
          <div>
            <section>
              <div className="section-head">
                <h2>Visible in the next 24 hours</h2>
                {visible.data && visible.data.passes.length > 0 && (
                  <button className="btn" onClick={() => downloadIcs(visible.data!.passes, "overhead-visible-passes.ics", lead)}>
                    Add all to calendar
                  </button>
                )}
              </div>
              {visible.data ? (
                <>
                  <NightBand
                    start={visible.data.window.start}
                    hours={visible.data.window.hours}
                    twilight={visible.data.twilight}
                    passes={visible.data.passes}
                    selectedKey={selected ? passKey(selected) : null}
                    onSelect={setSelected}
                  />
                  <p className="small muted" style={{ margin: "0.75rem 0" }}>
                    {visible.data.passes.length} visible passes from the {visible.data.objects_considered} brightest objects
                    (CelesTrak's naked-eye list and the space stations), at least 10° above the horizon.
                  </p>
                  {visible.data.passes.length > 0 ? (
                    <>
                      <ul className="pass-list">
                        {(showAll ? visible.data.passes : visible.data.passes.slice(0, LIST_CAP)).map((p) => (
                          <PassRow key={passKey(p)} p={p} showName selected={selected ? passKey(selected) === passKey(p) : false} onSelect={() => setSelected(p)} />
                        ))}
                      </ul>
                      {visible.data.passes.length > LIST_CAP && (
                        <button className="link-btn" style={{ marginTop: "0.75rem" }} onClick={() => setShowAll(!showAll)}>
                          {showAll ? "Show fewer" : `Show all ${visible.data.passes.length} visible passes`}
                        </button>
                      )}
                    </>
                  ) : (
                    <p className="notice">No bright satellite passes in the next 24 hours here. Check back tomorrow.</p>
                  )}
                </>
              ) : (
                <Status what="tonight's visible passes" slow={visible.slow} error={visible.error} onRetry={visible.reload} />
              )}
            </section>

            <section className="section">
              <div className="section-head">
                <h2>Every pass of one object, next 5 days</h2>
                <label className="field" style={{ minWidth: "14rem" }}>
                  <span className="sr-only">Object</span>
                  <select
                    className="input"
                    value={norad}
                    onChange={(e) => {
                      setSelected(null);
                      setParams({ norad: e.target.value });
                    }}
                  >
                    {!objects.some((o) => o.norad_id === norad) && <option value={norad}>Object {norad}</option>}
                    {objects.map((o) => (
                      <option key={o.norad_id} value={o.norad_id}>
                        {o.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {single.data ? (
                single.data.note ? (
                  <p className="notice">{single.data.note}</p>
                ) : (
                  <>
                    <p className="small muted" style={{ marginBottom: "0.75rem" }}>
                      {single.data.passes.length} passes of {single.data.object.name}, {single.data.passes.filter((p) => p.visible).length} visible.
                      Orbit data is {single.data.object.element_age_days?.toFixed(1)} days old; predictions drift by a few seconds per day of age.
                    </p>
                    <ul className="pass-list">
                      {single.data.passes.map((p) => (
                        <PassRow key={passKey(p)} p={p} showName={false} selected={selected ? passKey(selected) === passKey(p) : false} onSelect={() => setSelected(p)} />
                      ))}
                    </ul>
                  </>
                )
              ) : (
                <Status what="passes" slow={single.slow} error={single.error} onRetry={single.reload} />
              )}
            </section>
          </div>

          <aside className="panel sky-card" aria-label="Selected pass">
            {selected ? (
              <>
                <h2 style={{ fontSize: "var(--step-1)" }}>{selected.name}</h2>
                <p className="muted small">
                  {dayLocal(selected.rise)}, {timeLocal(selected.rise)} to {timeLocal(selected.set)}
                </p>
                <SkyPlot pass={selected} />
                <dl className="kv data">
                  <dt>Rises</dt>
                  <dd>
                    {timeLocal(selected.rise)} in the {compass(selected.rise_azimuth)}
                  </dd>
                  <dt>Highest</dt>
                  <dd>
                    {Math.round(selected.peak_elevation)}° in the {compass(selected.peak_azimuth)} at {timeLocal(selected.peak)}
                  </dd>
                  <dt>Sets</dt>
                  <dd>
                    {timeLocal(selected.set)} in the {compass(selected.set_azimuth)}
                  </dd>
                  <dt>Closest</dt>
                  <dd>{Math.round(selected.min_range_km).toLocaleString()} km away</dd>
                  <dt>Visible</dt>
                  <dd>
                    {selected.visible
                      ? `${timeLocal(selected.visible_start!)} to ${timeLocal(selected.visible_end!)}`
                      : selected.sun_altitude_at_peak > -6
                        ? "No: your sky is too bright"
                        : "No: it's in Earth's shadow"}
                  </dd>
                </dl>
                <p className="small faint" style={{ marginTop: "0.5rem" }}>
                  Amber: visible. Dashed grey: above the horizon but not visible. The centre of the circle is straight overhead.
                </p>

                <div className="reminder-box">
                  <label className="field">
                    <span>Remind me</span>
                    <select className="input" value={lead} onChange={(e) => setLead(Number(e.target.value))}>
                      {[5, 10, 15, 30].map((m) => (
                        <option key={m} value={m}>
                          {m} minutes before
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="btn-row">
                    {perm !== "unsupported" && (
                      <button className="btn primary" onClick={() => remind(selected)} disabled={hasReminder(selected) || perm === "denied"}>
                        {hasReminder(selected) ? "Reminder set" : "Notify me in this browser"}
                      </button>
                    )}
                    <button className="btn" onClick={() => downloadIcs([selected], `overhead-${selected.norad_id}.ics`, lead)}>
                      Add to calendar
                    </button>
                  </div>
                  <p className="small faint">
                    Browser reminders work while this tab stays open. Calendar reminders work even when it's closed.
                    {perm === "denied" && " Notifications are blocked for this site in your browser settings."}
                  </p>
                  {reminders.length > 0 && (
                    <ul className="small" style={{ margin: 0, paddingLeft: "1.1rem" }}>
                      {reminders.map((r) => (
                        <li key={r.key}>
                          {r.name}, {dayLocal(r.start).toLowerCase()} at {timeLocal(r.start)} ({r.leadMin} min before){" "}
                          <button className="link-btn" onClick={() => setReminders(removeReminder(r.key))}>
                            Remove
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            ) : (
              <p className="muted">Pick a pass to see its path across your sky.</p>
            )}
          </aside>
        </div>
      )}
    </main>
  );
}
