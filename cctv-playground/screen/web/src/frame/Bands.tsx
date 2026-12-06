import { useState } from "react";
import { clock } from "../state/time";
import type { CameraNote, NewHigh, RunModel } from "../state/types";
import { Triangle } from "../ui/Icon";
import { cameraSentence } from "./cameraBand";
import { bandFor, shownHigh, spokenFor } from "./newHigh";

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
  /** The alerts that became high since the guard's last action, at the front (not at the time looked at). */
  newHigh: NewHigh[];
  /** The replay front, in seconds since the run start. */
  front: number;
  sound: boolean;
  /** "Open A-010": open that card in the Inbox. */
  onOpen: (card: string) => void;
  /** The cameras that are degraded or not judged at the time the screen shows. */
  cameras: CameraNote[];
  /** "Show cameras": unfold the replay bar. */
  onShowCameras: () => void;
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
export function Bands({ model, down, error, startCommand, onRetry, onHideError, look, onReturn, newHigh, front, sound, onOpen, cameras, onShowCameras }: Props) {
  // The time of the newest alert the guard hid: alerts at or before it are not named again, a newer one brings the band back.
  const [hiddenAt, setHiddenAt] = useState<number | null>(null);
  const words = model && !look ? bandFor(newHigh, hiddenAt, front, sound) : null;
  const spoken = model && !look ? spokenFor(newHigh, hiddenAt, front, sound, (s) => clock(model, s)) : null;
  const hide = () => setHiddenAt(Math.max(...shownHigh(newHigh, hiddenAt, front).map((n) => n.at)));
  return (
    <>
      {words && (
        <div className="band high" role="alert">
          <Triangle size={22} />
          {/* The band says "2 s ago", which changes every second: screen readers get the alert's own time instead. */}
          <p className="sr">{spoken}</p>
          <p className="msg" aria-hidden="true"><strong>{words.strong}</strong> {words.text}</p>
          <div className="acts">
            <a className="bbtn solid" href="#/inbox" onClick={() => onOpen(words.open)}>{words.label}</a>
            <button className="bbtn" onClick={hide}>Hide this notice</button>
          </div>
        </div>
      )}
      {model && look && (
        <div className="band look" role="status">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4.2 12.5a7.3 7.3 0 107.3-8H7" /><path d="M9.8 1.6L6.6 4.5l3.2 2.9M11.5 8.4v4.3l2.9 1.8" /></svg>
          <p className="msg"><strong>Looking back at <span className="num">{clock(model, look.view)}</span>.</strong> This is what the screen showed then. The replay front stays at <span className="num">{clock(model, look.front)}</span>. Nothing you do here is logged, and Acknowledge and Close are off.</p>
          <div className="acts"><button className="bbtn solid" onClick={onReturn}>Return to the front, <span className="num">{clock(model, look.front)}</span></button></div>
        </div>
      )}
      {model && cameras.length > 0 && (
        <div className="band cam" role="status" aria-label="Camera status">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><rect x="2" y="6" width="13" height="10" rx="1" /><path d="M15 10l5-3v8l-5-3M3 3l16 16" /></svg>
          <p className="msg">
            <strong>Camera status.</strong>
            {cameras.map((note) => {
              const words = cameraSentence(model, note);
              return <span key={note.camera}> {words.before}<strong>{words.strong}</strong>{words.after}</span>;
            })}
          </p>
          <div className="acts"><button className="bbtn" onClick={onShowCameras}>Show cameras</button></div>
        </div>
      )}
      {down && (
        <Notice action={onRetry} label="Try again">
          <strong>The local server is not answering.</strong> Nothing can be saved or tested until it runs again. Start it on this Mac with <span className="num">{startCommand}</span>, then try again.
        </Notice>
      )}
      {error && <Notice action={onHideError} label="Hide this notice">{error}</Notice>}
    </>
  );
}
