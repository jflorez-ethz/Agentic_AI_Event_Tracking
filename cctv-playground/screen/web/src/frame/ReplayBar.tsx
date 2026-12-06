import { afterNext } from "../replay/looking";
import type { Replay } from "../replay/useReplay";
import { tapeSentence } from "../state/stateAt";
import type { RunModel, ScreenState } from "../state/types";
import { Chevron, PauseIcon, PlayIcon } from "../ui/Icon";
import { Lanes } from "./Lanes";
import { Tape } from "./Tape";

const SPEEDS = [1, 4, 16] as const;
const NO_PREVIOUS = "No earlier alert.";
const NO_NEXT = "No alert ahead.";
const END_ID = "why-end";

interface Props {
  model: RunModel;
  state: ScreenState;      // the screen at the replay time
  atFront: ScreenState;    // the screen at the front: its marks are the tape's
  replay: Replay;
  /** "Reset session" was pressed: the page asks first. */
  onReset: () => void;
  /** The bar is one line (`folded`) or unfolded (`open`). The lanes of the unfolded bar are drawn from this value. */
  bar: "folded" | "open";
  /** "Show cameras" or "Fold to one line" was pressed. */
  onBar: () => void;
}

export function ReplayBar({ model, state, atFront, replay, onReset, bar, onBar }: Props) {
  const looking = replay.view !== null;
  // the front is at the end of the run and the guard is not looking back: nothing more will play
  const atEnd = !looking && replay.front >= model.run.duration_s;
  const next = state.nextAt;
  const goNext = () => {
    const move = afterNext(next, replay.front, looking);
    if (move.move === "front") replay.jumpTo(move.to);
    else if (move.move === "look") replay.lookAt(move.to);
    else if (move.move === "return") replay.returnToFront();
  };
  const play = looking ? (
    <button className="fbtn solid" onClick={replay.returnToFront}>Return to the front</button>
  ) : replay.playing ? (
    <button className="fbtn solid" aria-label="Pause the replay" onClick={replay.pause}><PauseIcon />Pause</button>
  ) : (
    // at the end Play is off, and the visible line "End of the recording" is its reason
    <button
      className="fbtn solid"
      aria-label="Play the replay"
      aria-disabled={atEnd ? "true" : undefined}
      aria-describedby={atEnd ? END_ID : undefined}
      onClick={replay.play}
    ><PlayIcon />Play</button>
  );
  // The bar has no room for a line beside a button that is off: the reason is its description (for a screen reader) and its title.
  const noPrevious = state.previousAt === null;
  const noNext = !looking && next === null;
  const previous = (
    <>
      <button
        className="fbtn"
        aria-label="Go to the previous alert"
        aria-disabled={noPrevious ? "true" : undefined}
        aria-describedby={noPrevious ? "why-previous" : undefined}
        title={noPrevious ? NO_PREVIOUS : undefined}
        onClick={replay.previousAlert}
      >Previous alert</button>
      {noPrevious && <span className="sr" id="why-previous">{NO_PREVIOUS}</span>}
    </>
  );
  const nextButton = (
    <>
      <button
        className="fbtn"
        aria-label="Go to the next alert"
        aria-disabled={noNext ? "true" : undefined}
        aria-describedby={noNext ? "why-next" : undefined}
        title={noNext ? NO_NEXT : undefined}
        onClick={goNext}
      >Next alert</button>
      {noNext && <span className="sr" id="why-next">{NO_NEXT}</span>}
    </>
  );
  // the front never moves back, so playing the run again is a new session: the button asks through the Reset session dialog
  const end = atEnd && (
    <div className="ctl end">
      <span className="fsub" id={END_ID}>End of the recording</span>
      <button className="fbtn" onClick={onReset}>Replay from the start</button>
    </div>
  );
  const fold = (
    <button className="fbtn" aria-expanded={bar === "open"} onClick={onBar}>
      <Chevron up={bar === "folded"} />{bar === "open" ? "Fold to one line" : "Show cameras"}
    </button>
  );
  const reset = <button className="fbtn" aria-label="Reset session: clear the session log and start this recording again" onClick={onReset}>Reset session</button>;

  if (bar === "open") {
    return (
      <footer className="frame foot" aria-label="Replay controls and run timeline">
        <div className="transport">
          <div className="ctl">{previous}{play}{nextButton}</div>
          <div role="group" aria-label="Replay speed" className="ctl">
            <span className="fsub">Speed</span>
            {SPEEDS.map((n) => (
              <button key={n} className={`fbtn${replay.speed === n ? " on" : ""}`} aria-pressed={replay.speed === n} onClick={() => replay.setSpeed(n)}>{n}&times;</button>
            ))}
          </div>
          {end}
          <div className="ctl">{fold}{reset}</div>
        </div>
        <Lanes
          model={model} state={state} atFront={atFront} view={replay.view}
          total={model.run.duration_s} front={replay.front} onJump={replay.jumpTo} onLook={replay.lookAt}
        />
      </footer>
    );
  }
  return (
    <footer className={`frame foot folded${atEnd ? " atend" : ""}`} aria-label="Replay controls and run timeline">
      <div className="ctl">
        {play}
        <button className="fbtn on" aria-label={`Replay speed, ${replay.speed} times. Change the speed`} onClick={replay.nextSpeed}>{replay.speed}&times;</button>
        {previous}
        {nextButton}
        {end}
      </div>
      <div className="mid">
        <p className="sr">{tapeSentence(model, state, true, replay.front)}</p>
        <Tape model={model} marks={atFront.marks} front={replay.front} view={replay.view} onJump={replay.jumpTo} onLook={replay.lookAt} />
      </div>
      <div className="ctl">{fold}{reset}</div>
    </footer>
  );
}
