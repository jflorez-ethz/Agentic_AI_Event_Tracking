import type { RunSummary } from "../api";
import { axisLabels } from "./axis";
import { siteClock } from "./clock";

export function ReplayBar({ run }: { run: RunSummary }) {
  const labels = axisLabels(run.start, run.duration_s);
  const last = labels.length - 1;
  const sentence = `Run timeline, ${siteClock(run.start)} to ${siteClock(run.start, run.duration_s)}, folded to one line. The replay is at ${siteClock(run.start, 0, true)}.`;
  return (
    <footer className="frame foot folded" aria-label="Replay controls and run timeline">
      <div className="ctl">
        <button className="fbtn solid" aria-label="Pause the replay">
          <svg width="12" height="14" viewBox="0 0 12 14" aria-hidden="true"><path d="M1 1h3.5v12H1zM7.5 1H11v12H7.5z" fill="currentColor" /></svg>
          Pause
        </button>
        <button className="fbtn on" aria-label="Replay speed, 1 times. Change the speed">1&times;</button>
        <button className="fbtn" aria-label="Go to the next alert">Next alert</button>
      </div>
      <div className="mid">
        <p className="sr">{sentence}</p>
        <div aria-hidden="true" className="tape">
          <span className="base"></span>
          <span className="done" style={{ width: "0%" }}></span>
          <span className="axis" style={{ top: 26 }}>
            {labels.map((l, i) => (
              <span
                key={l.label}
                style={i === 0 ? { left: 0 } : i === last && l.pct === 100 ? { right: 0 } : { left: `${l.pct}%`, transform: "translateX(-50%)" }}
              >
                {l.label}
              </span>
            ))}
          </span>
        </div>
      </div>
      <div className="ctl">
        <button className="fbtn" aria-expanded="false">
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 8l4-4 4 4" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
          Show cameras
        </button>
        <button className="fbtn" aria-label="Reset session: clear the session log and start this recording again">Reset session</button>
      </div>
    </footer>
  );
}
