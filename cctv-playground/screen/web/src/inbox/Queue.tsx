import { Fragment } from "react";
import type { RunModel, ScreenState } from "../state/types";
import { Cross, Dash, Ring, Tick } from "../ui/Icon";
import { Strip } from "./Strip";

interface Props { model: RunModel; state: ScreenState; onOpen: (card: string) => void }

const COLUMNS = ["Priority", "Waiting", "Camera", "What the camera saw", "Roster", "Badge log", "Video"];
const ACK = "Acknowledged, not closed";

function Count({ n }: { n: number }) {
  return <span className={`count${n === 0 ? " zero" : ""} num`}>{n}</span>;
}

export function Queue({ model, state, onOpen }: Props) {
  const empty = state.groups.length === 0;
  return (
    <section className="board" aria-labelledby="q1">
      <div className="bhead">
        <h2 id="q1" tabIndex={-1}>Not acknowledged <Count n={state.count} /></h2>
        <span style={{ color: "var(--on-page)" }}>{state.summary}</span>
      </div>
      {empty ? (
        <p className="empty">No alerts. All {model.cameras.length} cameras are being analysed.</p>
      ) : (
        <>
          <div className="cols colhead sc" aria-hidden="true">{COLUMNS.map((c) => <span key={c}>{c}</span>)}</div>
          {state.groups.map((group) => (
            <Fragment key={group.key}>
              <h3 className="grp">{group.name}</h3>
              <ol className="list" aria-label={group.name}>
                {group.strips.map((strip) => <Strip key={strip.card} strip={strip} onOpen={onOpen} />)}
              </ol>
            </Fragment>
          ))}
          <div className="legend sc">
            <span><Tick />found</span>
            <span><Cross />checked, nothing found</span>
            <span><Ring />not checked</span>
            <span><Dash />nothing to check</span>
          </div>
        </>
      )}
      <h2 style={{ marginTop: 14 }}>{ACK} <Count n={state.acknowledged.length} /></h2>
      {state.acknowledged.length > 0 ? (
        <ol className="list" aria-label={ACK}>
          {state.acknowledged.map((strip) => <Strip key={strip.card} strip={strip} onOpen={onOpen} />)}
        </ol>
      ) : (
        <p className="empty">Nothing acknowledged yet. An alert you acknowledge waits here until someone closes it with a name and a reason.</p>
      )}
    </section>
  );
}
