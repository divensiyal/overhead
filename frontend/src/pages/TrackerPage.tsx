import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import FilterPanel, { defaultFilters, matches, type Filters } from "../components/FilterPanel";
import ObjectPanel from "../components/ObjectPanel";
import Status from "../components/Status";
import TimeControl from "../components/TimeControl";
import GlobeView, { simNow, type ClockState, type LiveInfo } from "../globe/GlobeView";
import type { CatalogPayload } from "../lib/api";
import { decodeCatalog } from "../lib/catalog";
import { relativeTime } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function TrackerPage() {
  const { data, error, slow, reload } = useApi<CatalogPayload>("/api/catalog");
  const objects = useMemo(() => (data ? decodeCatalog(data) : []), [data]);
  const byId = useMemo(() => new Map(objects.map((o) => [o.id, o.index])), [objects]);

  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const shown = useMemo(() => {
    const mask = new Uint8Array(objects.length);
    objects.forEach((o, i) => (mask[i] = matches(o, filters) ? 1 : 0));
    return mask;
  }, [objects, filters]);
  const shownCount = useMemo(() => shown.reduce((s, v) => s + v, 0), [shown]);

  const [params, setParams] = useSearchParams();
  const [selected, setSelected] = useState<number | null>(null);
  const [flyToken, setFlyToken] = useState(0);
  const [live, setLive] = useState<LiveInfo | null>(null);
  const [hover, setHover] = useState<{ index: number; x: number; y: number } | null>(null);
  const [ready, setReady] = useState(false);
  const [sky, setSky] = useState({ sunlit: 0, shadow: 0, time: 0 });

  const clock = useRef<ClockState>({ anchorWall: performance.now(), anchorSim: Date.now(), speed: 1 });
  const [speed, setSpeedState] = useState(1);
  const [isLive, setIsLive] = useState(true);
  const setSpeed = (s: number) => {
    clock.current = { anchorWall: performance.now(), anchorSim: simNow(clock.current), speed: s };
    setSpeedState(s);
    setIsLive(false);
  };
  const goLive = () => {
    clock.current = { anchorWall: performance.now(), anchorSim: Date.now(), speed: 1 };
    setSpeedState(1);
    setIsLive(true);
  };

  // Deep link: /?id=25544 selects and flies to an object.
  useEffect(() => {
    const id = Number(params.get("id"));
    if (id && byId.has(id)) {
      setSelected(byId.get(id)!);
      setFlyToken((t) => t + 1);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [byId]);

  const select = useCallback(
    (index: number | null, fly = false) => {
      setSelected(index);
      if (fly) setFlyToken((t) => t + 1);
      const next = new URLSearchParams(params);
      if (index === null) next.delete("id");
      else next.set("id", String(objects[index].id));
      setParams(next, { replace: true });
    },
    [objects, params, setParams],
  );

  const sel = selected !== null ? objects[selected] : null;
  const hovered = hover ? objects[hover.index] : null;

  return (
    <div className="tracker">
      <GlobeView
        objects={objects}
        shown={shown}
        selected={selected}
        clock={clock}
        flyToken={flyToken}
        onSelect={(i) => select(i)}
        onHover={setHover}
        onLive={setLive}
        onStats={setSky}
        onReady={() => setReady(true)}
      />

      {objects.length > 0 && (
        <FilterPanel
          objects={objects}
          filters={filters}
          setFilters={setFilters}
          shownCount={shownCount}
          sunlit={sky.sunlit}
          shadow={sky.shadow}
          onPick={(i) => select(i, true)}
        />
      )}

      {sel && <ObjectPanel obj={sel} live={live} onClose={() => select(null)} />}

      <TimeControl time={sky.time} speed={speed} isLive={isLive} setSpeed={setSpeed} goLive={goLive} />

      {hovered && hover && hover.index !== selected && (
        <div className="hover-tip" style={{ left: hover.x + 14, top: hover.y + 14 }}>
          <strong>{hovered.name}</strong>
          <span className="muted small">
            {hovered.cat}, {hovered.orbit}
          </span>
        </div>
      )}

      {(!data || !ready) && (
        <div className="globe-status">
          <Status what="orbits for every tracked object" slow={slow} error={error} onRetry={reload} />
        </div>
      )}

      {data?.refresh?.finished_at && (
        <p className="data-credit small faint">
          Orbit data from CelesTrak, refreshed {relativeTime(data.refresh.finished_at)}
        </p>
      )}
    </div>
  );
}
