const fmt = (o: Intl.DateTimeFormatOptions) => { const f = new Intl.DateTimeFormat("en-GB", o); return (iso: string) => f.format(new Date(iso)); };
export const day = fmt({ day: "numeric", month: "short", year: "numeric" });
export const clock = fmt({ hour: "2-digit", minute: "2-digit" });
/** Time since the first step, as 0:07. */
export const since = (start: string, iso: string) => { const n = Math.max(0, Math.round((Date.parse(iso) - Date.parse(start)) / 1000)); return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`; };
// The record is read long after, and by people elsewhere, so it is always in UTC.
export const dayUtc = fmt({ day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
export const clockUtc = fmt({ hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
const short = fmt({ day: "numeric", month: "short" });
/** The time today, or the date and time before that. */
export const when = (iso: string) => day(iso) === day(new Date().toISOString()) ? clock(iso) : `${short(iso)}, ${clock(iso)}`;
export function age(iso: string) {
  const min = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 60_000)), h = Math.floor(min / 60), d = Math.floor(h / 24);
  return d ? `${d}d ${h % 24}h` : h ? `${h}h ${min % 60}m` : `${min}m`;
}
