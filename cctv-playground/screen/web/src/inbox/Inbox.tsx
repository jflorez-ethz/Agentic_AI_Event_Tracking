import { clock } from "../state/time";
import type { RunModel, ScreenState } from "../state/types";
import { PriorityIcon, cellClass } from "./Priority";
import { Queue } from "./Queue";

interface Props {
  model: RunModel;
  state: ScreenState;
  onOpen: (card: string) => void;
  jumpTo: (s: number) => void;
}

/** What the right side says while no card is open. */
function NoneOpen({ model, state, jumpTo }: Pick<Props, "model" | "state" | "jumpTo">) {
  const next = state.nextAt;
  return (
    <article className="detail none" aria-labelledby="t1">
      <div style={{ maxWidth: "46ch", display: "flex", flexDirection: "column", gap: 10, alignItems: "center" }}>
        <h2 className="atitle" id="t1">No alert is open</h2>
        <p>A new alert appears in the queue on the left. A new high alert is also announced at the top of every view, with a sound.</p>
        {next !== null && (
          <>
            <p className="small" style={{ color: "var(--on-page)" }}>Recording: the next alert arrives at <span className="num">{clock(model, next)}</span>.</p>
            <button className="btn auto" onClick={() => jumpTo(next)}>Go to the next alert</button>
          </>
        )}
      </div>
    </article>
  );
}

export function Inbox({ model, state, onOpen, jumpTo }: Props) {
  const panel = state.panel;
  return (
    <main className="stage">
      <h1 className="sr">Inbox</h1>
      <Queue model={model} state={state} onOpen={onOpen} />
      {panel ? (
        <article className="detail" aria-labelledby="t1">
          <div className="dhead">
            <div className="who">
              <span className={`tag ${cellClass(panel.standing)} sc`}><PriorityIcon standing={panel.standing} tag />{panel.word}</span>
              <h2 className="atitle" id="t1">{panel.title}</h2>
              <p style={{ marginTop: 3, fontSize: 16, color: "var(--sub)" }}>
                <strong style={{ color: "var(--text)" }}>{panel.camera}</strong> {panel.area}, card <span className="num">{panel.card}</span>
              </p>
            </div>
          </div>
        </article>
      ) : (
        <NoneOpen model={model} state={state} jumpTo={jumpTo} />
      )}
    </main>
  );
}
