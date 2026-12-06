import { afterNext } from "../replay/looking";
import type { Replay } from "../replay/useReplay";
import { tapeSentence } from "../state/stateAt";
import type { RunModel, ScreenState } from "../state/types";
import { Chevron, PauseIcon, PlayIcon } from "../ui/Icon";
import { Tape } from "./Tape";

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
  const next = state.nextAt;
  const goNext = () => {
    const move = afterNext(next, replay.front, looking);
    if (move.move === "front") replay.jumpTo(move.to);
    else if (move.move === "look") replay.lookAt(move.to);
    else if (move.move === "return") replay.returnToFront();
  };
  return (
    <footer className={`frame foot${bar === "folded" ? " folded" : ""}`} aria-label="Replay controls and run timeline">
      <div className="ctl">
        {looking ? (
          <button className="fbtn solid" onClick={replay.returnToFront}>Return to the front</button>
        ) : replay.playing ? (
          <button className="fbtn solid" aria-label="Pause the replay" onClick={replay.pause}><PauseIcon />Pause</button>
        ) : (
          <button className="fbtn solid" aria-label="Play the replay" onClick={replay.play}><PlayIcon />Play</button>
        )}
        <button className="fbtn on" aria-label={`Replay speed, ${replay.speed} times. Change the speed`} onClick={replay.nextSpeed}>{replay.speed}&times;</button>
        <button
          className="fbtn"
          aria-label="Go to the previous alert"
          aria-disabled={state.previousAt === null ? "true" : undefined}
          onClick={replay.previousAlert}
        >Previous alert</button>
        <button
          className="fbtn"
          aria-label="Go to the next alert"
          aria-disabled={!looking && next === null ? "true" : undefined}
          onClick={goNext}
        >Next alert</button>
      </div>
      <div className="mid">
        <p className="sr">{tapeSentence(model, state, true, replay.front)}</p>
        <Tape model={model} marks={atFront.marks} front={replay.front} view={replay.view} onJump={replay.jumpTo} onLook={replay.lookAt} />
      </div>
      <div className="ctl">
        <button className="fbtn" aria-expanded={bar === "open"} onClick={onBar}>
          <Chevron up={bar === "folded"} />{bar === "open" ? "Fold to one line" : "Show cameras"}
        </button>
        <button className="fbtn" aria-label="Reset session: clear the session log and start this recording again" onClick={onReset}>Reset session</button>
      </div>
    </footer>
  );
}
