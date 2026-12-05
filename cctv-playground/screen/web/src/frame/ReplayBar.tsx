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
}

export function ReplayBar({ model, state, atFront, replay }: Props) {
  const next = state.nextAt;
  return (
    <footer className="frame foot folded" aria-label="Replay controls and run timeline">
      <div className="ctl">
        {replay.playing ? (
          <button className="fbtn solid" aria-label="Pause the replay" onClick={replay.pause}><PauseIcon />Pause</button>
        ) : (
          <button className="fbtn solid" aria-label="Play the replay" onClick={replay.play}><PlayIcon />Play</button>
        )}
        <button className="fbtn on" aria-label={`Replay speed, ${replay.speed} times. Change the speed`} onClick={replay.nextSpeed}>{replay.speed}&times;</button>
        <button
          className="fbtn"
          aria-label="Go to the next alert"
          aria-disabled={next === null ? "true" : undefined}
          onClick={() => { if (next !== null) replay.jumpTo(next); }}
        >Next alert</button>
      </div>
      <div className="mid">
        <p className="sr">{tapeSentence(model, state, true, replay.front)}</p>
        <Tape model={model} marks={atFront.marks} front={replay.front} />
      </div>
      <div className="ctl">
        <button className="fbtn" aria-expanded="false"><Chevron up />Show cameras</button>
        <button className="fbtn" aria-label="Reset session: clear the session log and start this recording again">Reset session</button>
      </div>
    </footer>
  );
}
