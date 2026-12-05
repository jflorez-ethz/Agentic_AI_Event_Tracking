export interface AxisLabel {
  label: string;
  pct: number;
}

const STEP_S = 120;

/** One label every 2 minutes from the run start to its end. `pct` is the place on the tape, in percent. */
export function axisLabels(startIso: string, durationS: number): AxisLabel[] {
  // The start is a site time: read its digits, never convert it to the browser's time zone.
  const [, h, m, s] = /T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(startIso) ?? [];
  const startS = Number(h) * 3600 + Number(m) * 60 + Number(s ?? 0);
  const labels: AxisLabel[] = [];
  for (let at = 0; at <= durationS; at += STEP_S) {
    const day = (startS + at) % 86400;
    const hh = String(Math.floor(day / 3600)).padStart(2, "0");
    const mm = String(Math.floor((day % 3600) / 60)).padStart(2, "0");
    labels.push({ label: `${hh}:${mm}`, pct: Math.round((at / durationS) * 10000) / 100 });
  }
  return labels;
}
