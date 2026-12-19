import { Link } from "react-router-dom";
import type { LiveInfo } from "../globe/GlobeView";
import type { ObjectDetail } from "../lib/api";
import type { CatalogObject } from "../lib/catalog";
import { CATEGORY_COLORS } from "../lib/colors";
import { nf, relativeTime } from "../lib/format";
import { useApi } from "../lib/useApi";

const MU = 398600.4418;
const RE = 6378.137;

interface Props {
  obj: CatalogObject;
  live: LiveInfo | null;
  onClose: () => void;
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <>
      <dt>{k}</dt>
      <dd>{v}</dd>
    </>
  );
}

export default function ObjectPanel({ obj, live, onClose }: Props) {
  const { data } = useApi<ObjectDetail>(`/api/objects/${obj.id}`);
  // Kepler's third law: a = (mu / n^2)^(1/3), n in rad/s.
  const n = (obj.mm * 2 * Math.PI) / 86400;
  const a = Math.cbrt(MU / (n * n));
  const apogee = a * (1 + obj.ecc) - RE;
  const perigee = a * (1 - obj.ecc) - RE;
  const sc = data?.satcat;
  const canPass = obj.orbit === "LEO" || obj.orbit === "HEO";

  return (
    <aside className="panel object-panel" aria-label={`Details for ${obj.name}`}>
      <div className="object-head">
        <div>
          <h2>{obj.name}</h2>
          <p className="muted small data">
            NORAD {obj.id}
            {obj.intl ? `, launch ${obj.intl}` : ""}
          </p>
        </div>
        <button className="btn" onClick={onClose} aria-label="Close details">
          Close
        </button>
      </div>

      <p className="cat-line">
        <span className="swatch" style={{ background: CATEGORY_COLORS[obj.cat] }} /> {obj.cat}
        {obj.bright && <span className="tag">bright</span>}
      </p>

      <h3 className="sub">Right now</h3>
      <dl className="kv data">
        {live ? (
          <>
            <Row k="Altitude" v={`${nf.format(Math.round(live.altKm))} km`} />
            <Row k="Speed" v={`${live.speedKmS.toFixed(2)} km/s (${nf.format(Math.round(live.speedKmS * 3600))} km/h)`} />
            <Row k="Over" v={`${Math.abs(live.lat).toFixed(2)}°${live.lat >= 0 ? "N" : "S"}, ${Math.abs(live.lon).toFixed(2)}°${live.lon >= 0 ? "E" : "W"}`} />
            <Row
              k="Sunlight"
              v={
                live.sunlit ? (
                  <span className="sunlit-text">
                    <span className="sun-dot" aria-hidden="true" /> In sunlight
                  </span>
                ) : (
                  "In Earth's shadow"
                )
              }
            />
          </>
        ) : (
          <Row k="Position" v="Computing…" />
        )}
      </dl>

      <h3 className="sub">Orbit</h3>
      <dl className="kv data">
        <Row k="Type" v={obj.orbit} />
        <Row k="Period" v={`${(1440 / obj.mm).toFixed(1)} min (${obj.mm.toFixed(2)} orbits/day)`} />
        <Row k="Height" v={`${nf.format(Math.round(perigee))} – ${nf.format(Math.round(apogee))} km`} />
        <Row k="Inclination" v={`${obj.inc.toFixed(2)}°`} />
        <Row k="Eccentricity" v={obj.ecc.toFixed(5)} />
        {data?.derived?.sun_synchronous && <Row k="Note" v="Sun-synchronous" />}
        <Row k="Elements from" v={relativeTime(obj.epoch)} />
      </dl>

      <h3 className="sub">Catalog</h3>
      <dl className="kv data">
        <Row k="Owner" v={obj.country} />
        <Row k="Operator" v={obj.operator} />
        <Row k="Launched" v={obj.launch ?? "Unknown"} />
        {sc?.rcs_m2 != null && <Row k="Radar size" v={`${Number(sc.rcs_m2).toFixed(2)} m² (${sc.size_bin})`} />}
      </dl>

      <div className="object-actions">
        {canPass && (
          <Link className="btn primary" to={`/passes?norad=${obj.id}`}>
            When can I see it?
          </Link>
        )}
        {sc && (
          <Link className="btn" to={`/classifier?norad=${obj.id}`}>
            Ask the classifier
          </Link>
        )}
      </div>
    </aside>
  );
}
