// The icons of the artboards. Each one is hidden from screen readers: the words next to it say the same.

interface Size { size?: number }

const hidden = { "aria-hidden": true } as const;

/** High: a filled triangle. */
export function Triangle({ size = 14 }: Size) {
  return <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}><path d="M6 1l5.2 9.6H.8z" fill="currentColor" /></svg>;
}

/** Medium: a filled diamond. */
export function Diamond({ size = 14 }: Size) {
  return <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}><path d="M6 .8L11.2 6 6 11.2.8 6z" fill="currentColor" /></svg>;
}

/** Explained by records: a sheet with a tick. */
export function Explained({ size = 16 }: Size) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" {...hidden} fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M3 1.8h7l3 3v9.4H3z" /><path d="M5.4 9.2l2 2 3.4-3.8" />
    </svg>
  );
}

/** Not confirmed by the agent: a dashed circle with a line. */
export function NotConfirmed({ size = 16 }: Size) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" {...hidden} fill="none" stroke="currentColor" strokeWidth="1.6">
      <circle cx="8" cy="8" r="6" strokeDasharray="3 2.2" /><path d="M5.4 8h5.2" />
    </svg>
  );
}

/** Being checked, or the agent adding context: an open circle that is not closed. */
export function Busy({ size = 12 }: Size) {
  const wide = size >= 16;
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}>
      <circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" strokeWidth={wide ? 1.8 : 2} strokeDasharray="14 28" />
    </svg>
  );
}

/** The four marks of a check. */
export function Tick({ size = 12, label }: Size & { label?: string }) {
  // with a label the tick is the only thing that says "done", so a screen reader gets it
  const says = label ? ({ role: "img", "aria-label": label } as const) : hidden;
  return <svg width={size} height={size} viewBox="0 0 12 12" {...says}><path d="M2 6.5l2.6 2.6L10 3.4" fill="none" stroke="currentColor" strokeWidth="2" /></svg>;
}
export function Cross({ size = 12 }: Size) {
  return <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}><path d="M2.5 2.5l7 7M9.5 2.5l-7 7" stroke="currentColor" strokeWidth="2" fill="none" /></svg>;
}
export function Ring({ size = 12 }: Size) {
  return <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}><circle cx="6" cy="6" r="4.1" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>;
}
export function Dash({ size = 12 }: Size) {
  return <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}><path d="M2.5 6h7" stroke="currentColor" strokeWidth="2" /></svg>;
}

/** Down for "open the cameras", up for "fold". */
export function Chevron({ size = 12, up = false }: Size & { up?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" {...hidden}>
      <path d={up ? "M2 8l4-4 4 4" : "M2 4l4 4 4-4"} fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

export function PauseIcon() {
  return <svg width="12" height="14" viewBox="0 0 12 14" {...hidden}><path d="M1 1h3.5v12H1zM7.5 1H11v12H7.5z" fill="currentColor" /></svg>;
}

export function PlayIcon() {
  return <svg width="12" height="14" viewBox="0 0 12 14" {...hidden}><path d="M1.5 1l9.5 6-9.5 6z" fill="currentColor" /></svg>;
}

/** A note: a circle with an "i". */
export function Info() {
  return <svg width="22" height="22" viewBox="0 0 22 22" {...hidden} fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 10v6M11 6.2v.8" /></svg>;
}

/** A warning: a circle with an exclamation mark. */
export function Warning() {
  return <svg width="22" height="22" viewBox="0 0 22 22" {...hidden} fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>;
}

/** A padlock: what no rule can do. */
export function Padlock() {
  return <svg width="22" height="22" viewBox="0 0 22 22" {...hidden} fill="none" stroke="currentColor" strokeWidth="2"><rect x="4" y="10" width="14" height="9" rx="1" /><path d="M7 10V7a4 4 0 018 0v3" /></svg>;
}
