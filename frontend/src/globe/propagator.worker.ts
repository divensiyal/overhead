/// <reference lib="webworker" />
// Runs SGP4 for every object off the main thread.
//
// The backend uses Skyfield (Python) for anything that has to be exact, like
// pass predictions. For drawing ~20k dots moving in real time, shipping the
// orbital elements once and propagating them in the browser is far cheaper
// than streaming positions: one update of 20k objects takes ~15 ms here,
// and the server does no work at all. Both sides run the same SGP4 model.
import {
  degreesLat,
  degreesLong,
  eciToEcf,
  eciToGeodetic,
  gstime,
  jday,
  json2satrec,
  propagate,
  shadowFraction,
  sunPos,
  type SatRec,
} from "satellite.js";

export type WorkerIn =
  | { type: "init"; omm: Record<string, unknown>[] }
  | { type: "tick"; time: number; seq: number }
  | { type: "orbit"; index: number; time: number };

export type WorkerOut =
  | { type: "ready"; count: number; failed: number }
  | { type: "positions"; seq: number; time: number; pos: Float64Array; state: Uint8Array }
  | {
      type: "orbit";
      index: number;
      ring: Float64Array; // Earth-fixed metres, one full orbit, as the orbit looks right now
      track: Float64Array; // [lon, lat] degrees along the next orbit (ground track)
      info: { lat: number; lon: number; altKm: number; speedKmS: number; sunlit: boolean } | null;
    };

const ctx = self as unknown as DedicatedWorkerGlobalScope;
let recs: (SatRec | null)[] = [];

// state codes per object: 0 in Earth's shadow, 1 sunlit, 2 could not propagate
const SHADOW = 0;
const LIT = 1;
const INVALID = 2;

function positionAt(rec: SatRec, date: Date) {
  const pv = propagate(rec, date);
  if (!pv || typeof pv.position !== "object" || !pv.position) return null;
  return pv as { position: { x: number; y: number; z: number }; velocity: { x: number; y: number; z: number } };
}

ctx.onmessage = (event: MessageEvent<WorkerIn>) => {
  const msg = event.data;
  if (msg.type === "init") {
    let failed = 0;
    recs = msg.omm.map((omm) => {
      try {
        const rec = json2satrec(omm as never);
        if (rec.error) {
          failed++;
          return null;
        }
        return rec;
      } catch {
        failed++;
        return null;
      }
    });
    ctx.postMessage({ type: "ready", count: recs.length, failed } satisfies WorkerOut);
    return;
  }

  if (msg.type === "tick") {
    const date = new Date(msg.time);
    const gmst = gstime(date);
    const sun = sunPos(jday(date)).rsun;
    const n = recs.length;
    const pos = new Float64Array(n * 3);
    const state = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      const rec = recs[i];
      const pv = rec ? positionAt(rec, date) : null;
      if (!pv) {
        state[i] = INVALID;
        continue;
      }
      const ecf = eciToEcf(pv.position as never, gmst) as { x: number; y: number; z: number };
      pos[3 * i] = ecf.x * 1000;
      pos[3 * i + 1] = ecf.y * 1000;
      pos[3 * i + 2] = ecf.z * 1000;
      state[i] = shadowFraction(sun, pv.position as never) < 0.5 ? LIT : SHADOW;
    }
    ctx.postMessage({ type: "positions", seq: msg.seq, time: msg.time, pos, state } satisfies WorkerOut, [
      pos.buffer,
      state.buffer,
    ]);
    return;
  }

  if (msg.type === "orbit") {
    const rec = recs[msg.index];
    if (!rec) {
      ctx.postMessage({ type: "orbit", index: msg.index, ring: new Float64Array(), track: new Float64Array(), info: null });
      return;
    }
    const now = new Date(msg.time);
    const gmstNow = gstime(now);
    const periodMin = (2 * Math.PI) / rec.no; // rec.no is mean motion in rad/min
    const steps = 180;
    const ring = new Float64Array((steps + 1) * 3);
    const track: number[] = [];
    for (let k = 0; k <= steps; k++) {
      const t = new Date(now.getTime() + (k / steps) * periodMin * 60_000);
      const pv = positionAt(rec, t);
      if (!pv) continue;
      // Orbit ring: inertial positions rotated by *today's* Earth angle, so the
      // closed ellipse passes through the satellite's current position.
      const e = eciToEcf(pv.position as never, gmstNow) as { x: number; y: number; z: number };
      ring.set([e.x * 1000, e.y * 1000, e.z * 1000], k * 3);
      // Ground track: each point uses Earth's angle at its own time.
      const g = eciToGeodetic(pv.position as never, gstime(t));
      track.push(degreesLong(g.longitude), degreesLat(g.latitude));
    }
    let info = null;
    const pv = positionAt(rec, now);
    if (pv) {
      const g = eciToGeodetic(pv.position as never, gmstNow);
      const v = pv.velocity;
      info = {
        lat: degreesLat(g.latitude),
        lon: degreesLong(g.longitude),
        altKm: g.height,
        speedKmS: Math.hypot(v.x, v.y, v.z),
        sunlit: shadowFraction(sunPos(jday(now)).rsun, pv.position as never) < 0.5,
      };
    }
    const trackArr = new Float64Array(track);
    ctx.postMessage({ type: "orbit", index: msg.index, ring, track: trackArr, info } satisfies WorkerOut, [
      ring.buffer,
      trackArr.buffer,
    ]);
  }
};
