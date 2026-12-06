import type { RunModel } from "../state/types";
import { WHY } from "../ui/Why";
import { Limit } from "./Pieces";
import { newRuleAddress } from "./route";
import { TestCard, TogetherCard } from "./TestCard";
import { useRuleTest } from "./useRuleTest";
import type { Overview } from "./types";

interface Props {
  model: RunModel;
  overview: Overview;
  row: Overview["rules"][number];
  onOpen: (card: string) => void;
}

/** Step 3, "New rule: test it": the draft and every active rule on the recorded alerts, in code. */
export function StepTest({ model, overview, row, onOpen }: Props) {
  const id = row.rule.id as string;
  const { answer, failed } = useRuleTest(model.run.id, row.rule);
  const go = (to: string) => { window.location.hash = to; };
  return (
    <div className="split"><div className="wide">
      <TestCard model={model} ruleId={id} alerts={overview.alerts} answer={answer} failed={failed} onOpen={onOpen} tableApart
        head={{ id, status: row.rule.status, word: row.status_word }}>
        <div className="btns" style={{ marginTop: 12 }}>
          <button type="button" className="btn main auto" aria-disabled={answer ? undefined : "true"} aria-describedby={answer ? undefined : failed ? WHY.failed : WHY.running}
            onClick={() => { if (answer) go(newRuleAddress(4, id)); }}>Go to Switch on</button>
          <button type="button" className="btn auto" onClick={() => go(newRuleAddress(2, id))}>Back to the draft</button>
          <button type="button" className="btn auto" onClick={() => go("#/rules")}>Keep as a draft and leave</button>
        </div>
      </TestCard>
    </div><div className="side">
      {answer && <TogetherCard ruleId={id} answer={answer} />}
      <Limit />
    </div></div>
  );
}
