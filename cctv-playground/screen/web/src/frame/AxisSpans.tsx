import type { AxisLabel } from "./axis";

/** The labels of a time axis, each at its place in percent: the first at the left edge, a last one at 100% at the right edge. */
export function AxisSpans({ labels }: { labels: AxisLabel[] }) {
  const last = labels.length - 1;
  return (
    <>
      {labels.map((l, i) => (
        <span
          key={l.label}
          style={i === 0 ? { left: 0 } : i === last && l.pct === 100 ? { right: 0 } : { left: `${l.pct}%`, transform: "translateX(-50%)" }}
        >
          {l.label}
        </span>
      ))}
    </>
  );
}
