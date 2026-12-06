import type { RunModel } from "../state/types";

export type View = "inbox" | "log" | "rules";

const VIEWS: { view: View; label: string }[] = [
  { view: "inbox", label: "Inbox" },
  { view: "log", label: "Shift log" },
  { view: "rules", label: "Site rules" },
];

interface Props {
  run: RunModel["run"];
  count: number;
  runCount: number;
  view: View;
  clock: string;
  onShift: string | null;
  onName: () => void;
  images: boolean;
  sound: boolean;
  theme: "light" | "dark";
  onImages: () => void;
  onSound: () => void;
  onTheme: (theme: "light" | "dark") => void;
}

export function Header({ run, count, runCount, view, clock, onShift, onName, images, sound, theme, onImages, onSound, onTheme }: Props) {
  return (
    <header className="frame head1">
      <div>
        <strong className="site-name">{run.name}</strong>
        <span className="fsub">{run.line}</span>
      </div>
      <nav aria-label="Views" className="views">
        {VIEWS.map(({ view: v, label }) => v === "rules" && !run.rules_on ? (
          // a run without site records has no rules: the item is there, and off
          <a key={v} className="fbtn" aria-disabled="true">{label}<span className="sr">, off for this run</span></a>
        ) : (
          <a key={v} className="fbtn" href={`#/${v}`} aria-current={v === view ? "page" : undefined}>
            {label}
            {v === "inbox" && (
              <span className="cnt num">{count}<span className="sr"> not acknowledged</span></span>
            )}
          </a>
        ))}
      </nav>
      <div className="right">
        <span className="live">Replay, not live</span>
        {runCount > 1 ? (
          <button className="fbtn" aria-haspopup="menu" aria-expanded="false" aria-label={`Run ${run.id}. Recorded run. Choose another run`}>
            <span className="fsub">Run</span>{" "}
            <span className="num">{run.id}</span>
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
          </button>
        ) : (
          <span className="fsub">Recorded run <span className="num">{run.id}</span></span>
        )}
        <span className="sc num clock" aria-label={`Replay time ${clock}`}>{clock}</span>
        <button className="fbtn who" aria-label={`On shift ${onShift ?? "Not set"}. Change the name`} onClick={onName}>
          <span className="fsub">On shift</span>{" "}{onShift ?? "Not set"}
        </button>
        <button className={`fbtn${images ? " on" : ""}`} role="switch" aria-checked={images} onClick={onImages}>
          <span className="fsub">Images</span>{" "}{images ? "On" : "Off"}
        </button>
        <button className={`fbtn${sound ? " on" : ""}`} role="switch" aria-checked={sound} onClick={onSound}>
          <span className="fsub">Sound</span>{" "}{sound ? "On" : "Off"}
        </button>
        <div role="group" aria-label="Colours" className="seg">
          <button className={`fbtn${theme === "light" ? " on" : ""}`} aria-pressed={theme === "light"} onClick={() => onTheme("light")}>Light</button>
          <button className={`fbtn${theme === "dark" ? " on" : ""}`} aria-pressed={theme === "dark"} onClick={() => onTheme("dark")}>Dark</button>
        </div>
      </div>
    </header>
  );
}
