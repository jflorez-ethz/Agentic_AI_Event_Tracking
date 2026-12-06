import { useCallback, useEffect, useRef, useState } from "react";
import type { RunSummary } from "../api";
import type { RunModel } from "../state/types";
import { Menu } from "../ui/Menu";

export type View = "inbox" | "log" | "rules" | "cameras";

const VIEWS: { view: View; label: string }[] = [
  { view: "inbox", label: "Inbox" },
  { view: "log", label: "Shift log" },
  { view: "rules", label: "Site rules" },
  { view: "cameras", label: "Cameras" },
];

interface Props {
  run: RunModel["run"];
  count: number;
  /** The runs of the settings file. With one the run is plain text, with more it is a menu. */
  runs: RunSummary[];
  /** The id of the run that was chosen in the menu. */
  onRun: (id: string) => void;
  view: View;
  clock: string;
  onShift: string | null;
  onName: () => void;
  nameOff: boolean;   // while looking back nothing is logged, so the name cannot be changed
  images: boolean;
  sound: boolean;
  theme: "light" | "dark";
  onImages: () => void;
  onSound: () => void;
  onTheme: (theme: "light" | "dark") => void;
}

/** What a run says about itself in the menu. */
const detailOf = (r: RunSummary) =>
  `${r.id}. ${r.cameras} cameras, ${r.cards} cards, ${r.minutes} minutes. ${r.rules_on ? "Site rules on." : "No site records: site rules off."}`;

/** The run: plain text with one run listed, a button with a menu under it with more. */
function RunControl({ run, runs, onRun }: { run: RunModel["run"]; runs: RunSummary[]; onRun: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const shut = useCallback(() => { setOpen(false); button.current?.focus(); }, []);

  // a click or a touch outside closes the menu; the focus goes back to the button unless the press landed on another control
  useEffect(() => {
    if (!open) return;
    const onPress = (e: PointerEvent) => {
      if (e.target instanceof Element && e.target.closest(".runmenu")) return;
      setOpen(false);
      window.setTimeout(() => { if (!document.activeElement || document.activeElement === document.body) button.current?.focus(); }, 0);
    };
    document.addEventListener("pointerdown", onPress);
    return () => document.removeEventListener("pointerdown", onPress);
  }, [open]);

  if (runs.length < 2) return <span className="fsub">Recorded run <span className="num">{run.id}</span></span>;
  return (
    <div className="runmenu">
      <button ref={button} className="fbtn" aria-haspopup="menu" aria-expanded={open} aria-label={`Run ${run.id}. Recorded run. Choose another run`}
        onClick={() => { if (open) shut(); else setOpen(true); }}
        onKeyDown={(e) => {
          // the keys open the menu here, so the key that was let go does not click the item that takes the focus
          if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (!open) setOpen(true); }
        }}>
        <span className="fsub">Run</span>{" "}
        <span className="num">{run.id}</span>
        <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d={open ? "M2 8l4-4 4 4" : "M2 4l4 4 4-4"} fill="none" stroke="currentColor" strokeWidth="2" /></svg>
      </button>
      {open && (
        <Menu label="Recorded runs" note="Each run keeps its own session and its own shift log." onClose={shut}
          items={runs.map((r) => ({ id: r.id, name: r.name, detail: detailOf(r), checked: r.id === run.id }))}
          onChoose={(id) => { setOpen(false); button.current?.focus(); if (id !== run.id) onRun(id); }} />
      )}
    </div>
  );
}

/** The reason the name cannot be changed. The header has no room for a visible line: a description and the title carry it. */
const NAME_OFF = "Off while looking back. Return to the front to act.";

export function Header({ run, count, runs, onRun, view, clock, onShift, onName, nameOff, images, sound, theme, onImages, onSound, onTheme }: Props) {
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
        <span className="live"><span className="live-long" aria-hidden="true">Replay, not live</span><span className="live-short" aria-hidden="true">Not live</span><span className="sr">Replay, not live</span></span>
        <RunControl run={run} runs={runs} onRun={onRun} />
        <span className="sc num clock" aria-label={`Replay time ${clock}`}>{clock}</span>
        <button className="fbtn who" aria-label={`On shift ${onShift ?? "Not set"}. Change the name`}
          aria-disabled={nameOff || undefined} aria-describedby={nameOff ? "why-who" : undefined} title={nameOff ? NAME_OFF : undefined}
          onClick={() => { if (!nameOff) onName(); }}>
          <span className="fsub">On shift</span>{" "}{onShift ?? "Not set"}
        </button>
        {nameOff && <span className="sr" id="why-who">{NAME_OFF}</span>}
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
