import { useLayoutEffect, useRef, type RefObject } from "react";
import { clock } from "../state/time";
import type { RunModel, ScreenState } from "../state/types";
import { nextAlert } from "./closing";
import { Panel, type ClosingProps } from "./Panel";
import { Queue } from "./Queue";

interface Props {
  model: RunModel;
  state: ScreenState;
  onOpen: (card: string) => void;
  /** Close the open card: no card is open afterwards. */
  onBack: () => void;
  /** The queue stands beside the panel (else an open card takes the stage alone). */
  side: boolean;
  onAcknowledge: () => void;
  /** The card the guard last acknowledged, until its panel has moved the focus on. */
  acknowledged: RefObject<string | null>;
  closing: ClosingProps;
  jumpTo: (s: number) => void;
  images: boolean;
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

export function Inbox({ model, state, onOpen, onBack, side, onAcknowledge, acknowledged, closing, jumpTo, images }: Props) {
  const panel = state.panel;
  // where the queue and the panel do not fit side by side, an open card takes the stage and the queue is not drawn
  const alone = !side && panel !== null;
  // the card that "Back to the queue" came from: its strip gets the focus once the queue is drawn again
  const cameFrom = useRef<string | null>(null);
  useLayoutEffect(() => {
    const card = cameFrom.current;
    if (!card || panel) return;
    cameFrom.current = null;
    const strips = Array.from(document.querySelectorAll<HTMLElement>("main section.board .strip"));
    const mine = strips.find((el) => el.querySelector(".cid")?.textContent === card) ?? strips[0];
    (mine?.querySelector<HTMLElement>("button.open") ?? document.getElementById("q1"))?.focus();
  }, [panel]);
  return (
    <main className={panel ? "stage haspanel" : "stage"}>
      <h1 className="sr">Inbox</h1>
      {!alone && <Queue model={model} state={state} onOpen={onOpen} />}
      {panel ? (
        <Panel
          key={panel.card} panel={panel} closing={closing} run={model.run.id} images={images} nearbyMinutes={Math.round(model.nearby_window_s / 60)}
          next={nextAlert(state)} onOpen={onOpen} onAcknowledge={onAcknowledge} acknowledged={acknowledged} inside={side}
          onBack={alone ? () => { cameFrom.current = panel.card; onBack(); } : null}
        />
      ) : (
        <NoneOpen model={model} state={state} jumpTo={jumpTo} />
      )}
    </main>
  );
}
