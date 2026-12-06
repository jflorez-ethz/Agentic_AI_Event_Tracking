import { clock } from "../state/time";
import type { RunModel } from "../state/types";

interface Props {
  model: RunModel | null;
  /** The server did not answer. */
  down: boolean;
  /** The sentence of a call the server refused, or null. */
  error: string | null;
  startCommand: string;
  onRetry: () => void;
  onHideError: () => void;
  /** Looking back: the time looked at and the front, in seconds since the run start; null at the front. */
  look: { view: number; front: number } | null;
  onReturn: () => void;
}

/** A notice that says something is wrong: dashed rule under it, one button. */
function Notice({ children, action, label }: { children: React.ReactNode; action: () => void; label: string }) {
  return (
    <div className="band off" role="alert">
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>
      <p className="msg">{children}</p>
      <div className="acts"><button className="bbtn" onClick={action}>{label}</button></div>
    </div>
  );
}

/** The bands under the header. They are on every view. */
export function Bands({ model, down, error, startCommand, onRetry, onHideError, look, onReturn }: Props) {
  return (
    <>
      {down && (
        <Notice action={onRetry} label="Try again">
          <strong>The local server is not answering.</strong> Nothing can be saved or tested until it runs again. Start it on this Mac with <span className="num">{startCommand}</span>, then try again.
        </Notice>
      )}
      {error && <Notice action={onHideError} label="Hide this notice">{error}</Notice>}
      {model && look && (
        <div className="band look" role="status">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4.2 12.5a7.3 7.3 0 107.3-8H7" /><path d="M9.8 1.6L6.6 4.5l3.2 2.9M11.5 8.4v4.3l2.9 1.8" /></svg>
          <p className="msg"><strong>Looking back at <span className="num">{clock(model, look.view)}</span>.</strong> This is what the screen showed then. The replay front stays at <span className="num">{clock(model, look.front)}</span>. Nothing you do here is logged, and Acknowledge and Close are off.</p>
          <div className="acts"><button className="bbtn solid" onClick={onReturn}>Return to the front, <span className="num">{clock(model, look.front)}</span></button></div>
        </div>
      )}
    </>
  );
}
