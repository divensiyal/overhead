// Pass reminders.
//
// Two mechanisms, because a website can't run code after you close it
// without a push server:
//   * browser notifications, scheduled while this tab is open;
//   * a calendar file (.ics) with an alarm, which your calendar app fires
//     even when the site is closed or you're on your phone.
import type { Pass } from "./api";
import { compass, timeLocal } from "./format";

export interface Reminder {
  key: string;
  norad: number;
  name: string;
  start: string; // visible start (ISO)
  end: string;
  leadMin: number;
  detail: string;
}

const STORE = "overhead.reminders";
const timers = new Map<string, number>();

export function describePass(p: Pass): string {
  const from = compass(p.rise_azimuth);
  const to = compass(p.set_azimuth);
  return `Look ${from}. Rises ${from} at ${timeLocal(p.rise)}, highest ${Math.round(p.peak_elevation)}° in the ${compass(
    p.peak_azimuth,
  )} at ${timeLocal(p.peak)}, sets ${to} at ${timeLocal(p.set)}.`;
}

export function loadReminders(): Reminder[] {
  try {
    const list = JSON.parse(localStorage.getItem(STORE) ?? "[]") as Reminder[];
    return list.filter((r) => new Date(r.end).getTime() > Date.now());
  } catch {
    return [];
  }
}

function save(list: Reminder[]) {
  try {
    localStorage.setItem(STORE, JSON.stringify(list));
  } catch {
    /* storage unavailable (private mode): reminders just won't persist */
  }
}

export function notificationsSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}

export async function ensurePermission(): Promise<NotificationPermission> {
  if (!notificationsSupported()) return "denied";
  if (Notification.permission === "default") return Notification.requestPermission();
  return Notification.permission;
}

export function scheduleAll(list: Reminder[] = loadReminders()) {
  timers.forEach((t) => window.clearTimeout(t));
  timers.clear();
  if (!notificationsSupported() || Notification.permission !== "granted") return;
  for (const r of list) {
    const fireAt = new Date(r.start).getTime() - r.leadMin * 60_000;
    const delay = fireAt - Date.now();
    if (delay < -60_000 || delay > 2_000_000_000) continue; // past, or beyond setTimeout's range
    timers.set(
      r.key,
      window.setTimeout(() => {
        new Notification(`${r.name} in ${r.leadMin} minutes`, { body: r.detail, tag: r.key });
      }, Math.max(0, delay)),
    );
  }
}

export function addReminder(p: Pass, leadMin: number): Reminder[] {
  const key = `${p.norad_id}-${p.visible_start ?? p.rise}`;
  const list = loadReminders().filter((r) => r.key !== key);
  list.push({
    key,
    norad: p.norad_id,
    name: p.name,
    start: p.visible_start ?? p.rise,
    end: p.visible_end ?? p.set,
    leadMin,
    detail: describePass(p),
  });
  list.sort((a, b) => a.start.localeCompare(b.start));
  save(list);
  scheduleAll(list);
  return list;
}

export function removeReminder(key: string): Reminder[] {
  const list = loadReminders().filter((r) => r.key !== key);
  save(list);
  scheduleAll(list);
  return list;
}
