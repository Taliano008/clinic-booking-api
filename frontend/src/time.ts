// Everything is shown in clinic time, whatever the device is set to.
export const ZONE = "Africa/Nairobi";

const format = (options: Intl.DateTimeFormatOptions, timeZone = ZONE) =>
  new Intl.DateTimeFormat("en-GB", { ...options, timeZone });

const TIME = format({ hour: "2-digit", minute: "2-digit" });
const DAY = format({ weekday: "long", day: "numeric", month: "long" });
const WEEKDAY = format({ weekday: "short" }, "UTC");
const MONTH = format({ month: "short" }, "UTC");
const ISO = new Intl.DateTimeFormat("en-CA", { timeZone: ZONE });

export const timeOf = (iso: string) => TIME.format(new Date(iso));
export const dayOf = (iso: string) => DAY.format(new Date(iso));
export const dateOf = (iso: string) => ISO.format(new Date(iso));

/** The next `count` clinic dates, starting today. */
export function upcomingDays(count: number, now = new Date()) {
  const today = new Date(`${ISO.format(now)}T00:00:00Z`);
  return Array.from({ length: count }, (_, i) => {
    const d = new Date(today.getTime() + i * 86_400_000);
    return {
      iso: d.toISOString().slice(0, 10),
      weekday: i === 0 ? "Today" : WEEKDAY.format(d),
      day: d.getUTCDate(),
      month: MONTH.format(d),
    };
  });
}
