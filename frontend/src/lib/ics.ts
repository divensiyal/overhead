// Calendar export (RFC 5545) so pass alerts work even with the site closed.
import type { Pass } from "./api";
import { describePass } from "./reminders";

const stamp = (iso: string) => new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");

function escape(text: string) {
  return text.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n");
}

export function passesToIcs(passes: Pass[], leadMin = 10): string {
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Overhead//Satellite passes//EN", "CALSCALE:GREGORIAN"];
  for (const p of passes) {
    const start = p.visible_start ?? p.rise;
    const end = p.visible_end ?? p.set;
    lines.push(
      "BEGIN:VEVENT",
      `UID:${p.norad_id}-${stamp(start)}@overhead`,
      `DTSTAMP:${stamp(new Date().toISOString())}`,
      `DTSTART:${stamp(start)}`,
      `DTEND:${stamp(end)}`,
      `SUMMARY:${escape(`${p.name} visible overhead`)}`,
      `DESCRIPTION:${escape(describePass(p))}`,
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${escape(`${p.name} in ${leadMin} minutes`)}`,
      `TRIGGER:-PT${leadMin}M`,
      "END:VALARM",
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  return lines.join("\r\n");
}

export function downloadIcs(passes: Pass[], filename: string, leadMin = 10) {
  const blob = new Blob([passesToIcs(passes, leadMin)], { type: "text/calendar;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
