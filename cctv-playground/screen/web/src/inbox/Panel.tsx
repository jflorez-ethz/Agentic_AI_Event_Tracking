import type { PanelState } from "../state/types";
import { AlertLog } from "./AlertLog";
import { Checked } from "./Checked";
import { Figures } from "./Figures";
import { Lifeline } from "./Lifeline";
import { Nearby } from "./Nearby";
import { Nums } from "./Nums";
import { PriorityIcon, cellClass } from "./Priority";
import { RuleBox } from "./RuleBox";
import { SuggestRule } from "./SuggestRule";
import { YourPart } from "./YourPart";

interface Props {
  panel: PanelState;
  run: string;
  images: boolean;
  nearbyMinutes: number;
  onOpen: (card: string) => void;
  onAcknowledge: () => void;
}

/** The alert panel: one card, every word of it from the state function. */
export function Panel({ panel, run, images, nearbyMinutes, onOpen, onAcknowledge }: Props) {
  return (
    <article className="detail" aria-labelledby="t1">
      <div className="dhead">
        <div className="who">
          <span className={`tag ${cellClass(panel.standing)} sc`}><PriorityIcon standing={panel.standing} tag />{panel.word}</span>
          <h2 className="atitle" id="t1">{panel.title}</h2>
          <p style={{ marginTop: 3, fontSize: 16, color: "var(--sub)" }}>
            <strong style={{ color: "var(--text)" }}>{panel.camera}</strong> {panel.area}, card <span className="num">{panel.card}</span>
          </p>
        </div>
        <div className="when">
          <div className="pills sc">
            <span className={`pill${panel.pill.inverse ? " inv" : ""}`}><Nums text={panel.pill.text} /></span>
            <span className="small">{panel.pillNote}</span>
          </div>
          <Lifeline steps={panel.lifeline} />
        </div>
      </div>
      <div className="two">
        <div className="left">
          <YourPart panel={panel} onAcknowledge={onAcknowledge} />
          <Checked panel={panel} />
          <Nearby nearby={panel.nearby} minutes={nearbyMinutes} onOpen={onOpen} />
        </div>
        <div className="right">
          <Figures panel={panel} run={run} images={images} />
          {panel.rule && <RuleBox rule={panel.rule} />}
          <AlertLog log={panel.log} />
          {panel.suggest && <SuggestRule card={panel.card} suggest={panel.suggest} />}
        </div>
      </div>
    </article>
  );
}
