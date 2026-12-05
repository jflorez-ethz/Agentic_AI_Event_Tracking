/** A site time as "13:50" or "13:50:00", `plusS` seconds after the ISO time. The digits are read as they are, never moved to the browser's time zone. */
export function siteClock(iso: string, plusS = 0, seconds = false): string {
  const [, h, m, s] = /T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(iso) ?? [];
  const day = (((Number(h) * 3600 + Number(m) * 60 + Number(s ?? 0) + plusS) % 86400) + 86400) % 86400;
  const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
  const hhmm = `${two(day / 3600)}:${two((day % 3600) / 60)}`;
  return seconds ? `${hhmm}:${two(day % 60)}` : hhmm;
}
