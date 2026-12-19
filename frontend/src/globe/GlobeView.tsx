import { useEffect, useRef } from "react";
import {
  Cartesian2,
  Cartesian3,
  Color,
  HorizontalOrigin,
  ImageryLayer,
  JulianDate,
  LabelCollection,
  LabelStyle,
  Material,
  NearFarScalar,
  PointPrimitive,
  PointPrimitiveCollection,
  Polyline,
  PolylineCollection,
  ScreenSpaceEventHandler,
  ScreenSpaceEventType,
  TileMapServiceImageryProvider,
  VerticalOrigin,
  Viewer,
  buildModuleUrl,
  type Label,
} from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import type { CatalogObject } from "../lib/catalog";
import { toOmm } from "../lib/catalog";
import { CATEGORY_COLORS, SUNLIT } from "../lib/colors";
import type { WorkerIn, WorkerOut } from "./propagator.worker";

export interface ClockState {
  anchorWall: number; // performance.now() when the clock was last set
  anchorSim: number; // simulated epoch ms at that moment
  speed: number; // simulated seconds per real second
}

export function simNow(c: ClockState): number {
  return c.anchorSim + (performance.now() - c.anchorWall) * c.speed;
}

export interface LiveInfo {
  lat: number;
  lon: number;
  altKm: number;
  speedKmS: number;
  sunlit: boolean;
}

interface Props {
  objects: CatalogObject[];
  shown: Uint8Array;
  selected: number | null;
  clock: React.MutableRefObject<ClockState>;
  flyToken: number;
  onSelect: (index: number | null) => void;
  onHover: (h: { index: number; x: number; y: number } | null) => void;
  onLive: (info: LiveInfo | null) => void;
  onStats: (s: { sunlit: number; shadow: number; time: number }) => void;
  onReady: () => void;
}

const SIZE: Record<string, number> = {
  "Working satellite": 3,
  "Inactive satellite": 2.5,
  "Rocket body": 3,
  Debris: 2,
  Unknown: 2,
};

/** Guess a longitude from the browser's UTC offset, to open the globe over the viewer's side of Earth. */
function guessLongitude(): number {
  return Math.max(-180, Math.min(180, -new Date().getTimezoneOffset() / 4));
}

export default function GlobeView(props: Props) {
  const container = useRef<HTMLDivElement>(null);
  const propsRef = useRef(props);
  propsRef.current = props;

  const viewerRef = useRef<Viewer | null>(null);
  const workerRef = useRef<Worker | null>(null);
  const pointsRef = useRef<PointPrimitiveCollection | null>(null);
  const pointList = useRef<PointPrimitive[]>([]);
  const stateRef = useRef<Uint8Array>(new Uint8Array());
  const posRef = useRef<Float64Array>(new Float64Array());
  const linesRef = useRef<{ ring: Polyline; track: Polyline } | null>(null);
  const labelRef = useRef<Label | null>(null);
  const colorsRef = useRef<Record<string, { lit: Color; dim: Color }>>({});

  // ---- one-time viewer setup ------------------------------------------------
  useEffect(() => {
    if (!container.current) return;
    const viewer = new Viewer(container.current, {
      baseLayer: ImageryLayer.fromProviderAsync(
        TileMapServiceImageryProvider.fromUrl(buildModuleUrl("Assets/Textures/NaturalEarthII")),
      ),
      baseLayerPicker: false,
      geocoder: false,
      homeButton: false,
      sceneModePicker: false,
      navigationHelpButton: false,
      animation: false,
      timeline: false,
      fullscreenButton: false,
      infoBox: false,
      selectionIndicator: false,
      shouldAnimate: false,
    });
    viewerRef.current = viewer;
    const scene = viewer.scene;
    scene.globe.enableLighting = true; // day/night terminator follows the simulated clock
    // Cesium normally switches lighting off when zoomed in; keep it, since
    // whether the ground is dark is the whole point of pass visibility.
    scene.globe.lightingFadeOutDistance = 1;
    scene.globe.lightingFadeInDistance = 2;
    scene.globe.showGroundAtmosphere = true;
    // No star field: distant GEO satellites would be indistinguishable from stars.
    if (scene.skyBox) scene.skyBox.show = false;
    if (scene.moon) scene.moon.show = false;
    scene.backgroundColor = Color.fromCssColorString("#070f22");
    viewer.imageryLayers.layerAdded.addEventListener((layer) => {
      layer.brightness = 0.85;
      layer.saturation = 0.7;
    });
    scene.screenSpaceCameraController.minimumZoomDistance = 1_200_000;
    scene.screenSpaceCameraController.maximumZoomDistance = 250_000_000;
    viewer.camera.setView({ destination: Cartesian3.fromDegrees(guessLongitude(), 15, 26_000_000) });

    for (const [cat, hex] of Object.entries(CATEGORY_COLORS)) {
      const lit = Color.fromCssColorString(hex);
      colorsRef.current[cat] = { lit, dim: lit.withAlpha(0.3) };
    }

    const points = scene.primitives.add(new PointPrimitiveCollection()) as PointPrimitiveCollection;
    pointsRef.current = points;
    const polylines = scene.primitives.add(new PolylineCollection()) as PolylineCollection;
    const amber = Color.fromCssColorString(SUNLIT);
    linesRef.current = {
      ring: polylines.add({ positions: [], width: 1.5, material: Material.fromType("Color", { color: amber.withAlpha(0.85) }), show: false }),
      track: polylines.add({ positions: [], width: 1, material: Material.fromType("Color", { color: amber.withAlpha(0.45) }), show: false }),
    };
    const labels = scene.primitives.add(new LabelCollection()) as LabelCollection;
    labelRef.current = labels.add({
      position: Cartesian3.ZERO,
      show: false,
      font: "600 13px 'Archivo Variable', sans-serif",
      fillColor: Color.fromCssColorString("#e6eaf2"),
      outlineColor: Color.fromCssColorString("#0d1830"),
      outlineWidth: 3,
      style: LabelStyle.FILL_AND_OUTLINE,
      pixelOffset: new Cartesian2(12, -10),
      horizontalOrigin: HorizontalOrigin.LEFT,
      verticalOrigin: VerticalOrigin.BOTTOM,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    });

    // Picking: click selects, hover shows a name.
    const handler = new ScreenSpaceEventHandler(scene.canvas);
    const pickIndex = (pos: Cartesian2): number | null => {
      const picked = scene.pick(pos, 6, 6);
      return picked && picked.primitive instanceof PointPrimitive && typeof picked.id === "number" ? picked.id : null;
    };
    handler.setInputAction((e: { position: Cartesian2 }) => {
      propsRef.current.onSelect(pickIndex(e.position));
    }, ScreenSpaceEventType.LEFT_CLICK);
    let hoverPending = false;
    handler.setInputAction((e: { endPosition: Cartesian2 }) => {
      if (hoverPending) return;
      hoverPending = true;
      requestAnimationFrame(() => {
        hoverPending = false;
        const idx = pickIndex(e.endPosition);
        scene.canvas.style.cursor = idx === null ? "" : "pointer";
        propsRef.current.onHover(idx === null ? null : { index: idx, x: e.endPosition.x, y: e.endPosition.y });
      });
    }, ScreenSpaceEventType.MOUSE_MOVE);

    // Propagation worker.
    const worker = new Worker(new URL("./propagator.worker.ts", import.meta.url), { type: "module" });
    workerRef.current = worker;
    let seq = 0;
    let busy = false;
    const scratch = new Cartesian3();
    worker.onmessage = (event: MessageEvent<WorkerOut>) => {
      const msg = event.data;
      if (msg.type === "ready") {
        propsRef.current.onReady();
        return;
      }
      if (msg.type === "positions") {
        busy = false;
        const list = pointList.current;
        if (msg.pos.length !== list.length * 3) return; // catalog changed meanwhile
        const prev = stateRef.current;
        const shown = propsRef.current.shown;
        const objs = propsRef.current.objects;
        let lit = 0;
        let shadow = 0;
        for (let i = 0; i < list.length; i++) {
          const p = list[i];
          const s = msg.state[i];
          if (s === 2) {
            p.show = false;
            continue;
          }
          scratch.x = msg.pos[3 * i];
          scratch.y = msg.pos[3 * i + 1];
          scratch.z = msg.pos[3 * i + 2];
          p.position = scratch; // setter copies the value
          if (prev[i] !== s && i !== propsRef.current.selected) {
            const c = colorsRef.current[objs[i].cat] ?? colorsRef.current.Unknown;
            p.color = s === 1 ? c.lit : c.dim;
          }
          const visible = shown[i] === 1;
          p.show = visible;
          if (visible) {
            if (s === 1) lit++;
            else shadow++;
          }
        }
        stateRef.current = msg.state;
        posRef.current = msg.pos;
        viewer.clock.currentTime = JulianDate.fromDate(new Date(msg.time));
        const sel = propsRef.current.selected;
        if (sel !== null && labelRef.current && msg.state[sel] !== 2) {
          labelRef.current.position = new Cartesian3(msg.pos[3 * sel], msg.pos[3 * sel + 1], msg.pos[3 * sel + 2]);
        }
        propsRef.current.onStats({ sunlit: lit, shadow, time: msg.time });
        return;
      }
      if (msg.type === "orbit") {
        if (msg.index !== propsRef.current.selected || !linesRef.current) return;
        const ring: Cartesian3[] = [];
        for (let k = 0; k + 2 < msg.ring.length; k += 3) ring.push(new Cartesian3(msg.ring[k], msg.ring[k + 1], msg.ring[k + 2]));
        const track: Cartesian3[] = [];
        for (let k = 0; k + 1 < msg.track.length; k += 2) track.push(Cartesian3.fromDegrees(msg.track[k], msg.track[k + 1], 25_000));
        linesRef.current.ring.positions = ring;
        linesRef.current.track.positions = track;
        linesRef.current.ring.show = ring.length > 1;
        linesRef.current.track.show = track.length > 1;
        propsRef.current.onLive(msg.info);
      }
    };

    const tick = window.setInterval(() => {
      if (busy || pointList.current.length === 0) return;
      busy = true;
      worker.postMessage({ type: "tick", time: simNow(propsRef.current.clock.current), seq: ++seq } satisfies WorkerIn);
    }, 250);
    const orbitTimer = window.setInterval(() => {
      const sel = propsRef.current.selected;
      if (sel !== null) {
        worker.postMessage({ type: "orbit", index: sel, time: simNow(propsRef.current.clock.current) } satisfies WorkerIn);
      }
    }, 1500);

    return () => {
      window.clearInterval(tick);
      window.clearInterval(orbitTimer);
      handler.destroy();
      worker.terminate();
      viewer.destroy();
      viewerRef.current = null;
    };
  }, []);

  // ---- (re)load the catalog into points + worker ----------------------------
  useEffect(() => {
    const points = pointsRef.current;
    const worker = workerRef.current;
    if (!points || !worker) return;
    points.removeAll();
    const list: PointPrimitive[] = [];
    const scale = new NearFarScalar(1.5e6, 1.7, 6e7, 0.7);
    for (const o of props.objects) {
      const c = colorsRef.current[o.cat] ?? colorsRef.current.Unknown;
      list.push(
        points.add({
          id: o.index,
          position: Cartesian3.ZERO,
          color: c.lit,
          pixelSize: SIZE[o.cat] ?? 2,
          scaleByDistance: scale,
          show: false,
        }),
      );
    }
    pointList.current = list;
    stateRef.current = new Uint8Array(list.length).fill(255);
    worker.postMessage({ type: "init", omm: props.objects.map(toOmm) } satisfies WorkerIn);
  }, [props.objects]);

  // ---- selection highlight ---------------------------------------------------
  const lastSelected = useRef<number | null>(null);
  useEffect(() => {
    const list = pointList.current;
    const prev = lastSelected.current;
    if (prev !== null && list[prev]) {
      const o = props.objects[prev];
      const c = colorsRef.current[o?.cat] ?? colorsRef.current.Unknown;
      list[prev].pixelSize = SIZE[o?.cat] ?? 2;
      list[prev].outlineWidth = 0;
      list[prev].color = stateRef.current[prev] === 0 ? c.dim : c.lit;
    }
    const sel = props.selected;
    if (sel !== null && list[sel]) {
      list[sel].pixelSize = 9;
      list[sel].color = Color.fromCssColorString("#e6eaf2");
      list[sel].outlineColor = Color.fromCssColorString(SUNLIT);
      list[sel].outlineWidth = 2.5;
      if (labelRef.current) {
        labelRef.current.text = props.objects[sel]?.name ?? "";
        labelRef.current.show = true;
      }
      workerRef.current?.postMessage({ type: "orbit", index: sel, time: simNow(props.clock.current) } satisfies WorkerIn);
    } else {
      if (labelRef.current) labelRef.current.show = false;
      if (linesRef.current) {
        linesRef.current.ring.show = false;
        linesRef.current.track.show = false;
      }
      props.onLive(null);
    }
    lastSelected.current = sel;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.selected, props.objects]);

  // ---- fly the camera to the selected object -----------------------------------
  useEffect(() => {
    const sel = props.selected;
    const viewer = viewerRef.current;
    if (!props.flyToken || sel === null || !viewer) return;
    const go = () => {
      const p = posRef.current;
      if (p.length < 3 * (sel + 1) || stateRef.current[sel] === 2) return false;
      const here = new Cartesian3(p[3 * sel], p[3 * sel + 1], p[3 * sel + 2]);
      const r = Cartesian3.magnitude(here);
      const dest = Cartesian3.multiplyByScalar(here, (r + Math.max(6_000_000, r * 0.9)) / r, new Cartesian3());
      viewer.camera.flyTo({ destination: dest, duration: 1.6 });
      return true;
    };
    if (!go()) {
      const t = window.setTimeout(go, 600);
      return () => window.clearTimeout(t);
    }
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.flyToken]);

  return <div ref={container} className="globe" aria-label="3D globe showing tracked objects in orbit" />;
}
