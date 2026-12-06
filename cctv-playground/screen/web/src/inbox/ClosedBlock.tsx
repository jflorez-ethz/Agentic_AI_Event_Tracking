import type { ReactNode, Ref } from "react";

interface Props {
  /** "Closed by NAME at HH:MM:SS: REASON." from the state function. */
  line: string;
  lineRef: Ref<HTMLParagraphElement>;
  /** The report (or the short No report block) of the closed card, drawn here and nowhere else in the panel. */
  report: ReactNode;
  /** The card the Next alert button opens, or null when no card is left. */
  next: { card: string; text: string } | null;
  onOpen: (card: string) => void;
}

/** What the panel says first after a close: one row with what was done and the way to the next alert, then the report. */
export function ClosedBlock({ line, lineRef, report, next, onOpen }: Props) {
  return (
    <div className="closedblock">
      <div className="closedrow">
        <p className="closedline" role="status" tabIndex={-1} ref={lineRef}>{line}</p>
        <div className="btns">
          <button
            type="button"
            className={`btn auto${next ? " main" : ""}`}
            aria-disabled={next ? undefined : true}
            aria-describedby={next ? undefined : "nonext"}
            onClick={() => { if (next) onOpen(next.card); }}
          >{next ? next.text : "Next alert"}</button>
          {!next && <span id="nonext" className="small sub">No other alert is waiting.</span>}
        </div>
      </div>
      {report}
    </div>
  );
}
