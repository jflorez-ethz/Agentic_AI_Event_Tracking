import { useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { ReportDraft } from "../api";
import type { PanelState, SessionEvent } from "../state/types";
import { isShortcut } from "../ui/typing";
import { AlertLog } from "./AlertLog";
import { Checked } from "./Checked";
import { ClosedBlock } from "./ClosedBlock";
import { Figures } from "./Figures";
import { Lifeline } from "./Lifeline";
import { Nearby } from "./Nearby";
import type { Answering, Form } from "./closing";
import { Nums } from "./Nums";
import { PriorityIcon, cellClass } from "./Priority";
import { Report } from "./Report";
import { RuleBox } from "./RuleBox";
import { SuggestRule } from "./SuggestRule";
import { YourPart } from "./YourPart";

/** What the panel needs to answer an alert: the name on shift, the reasons, the session's lines and the two calls. */
export interface ClosingProps {
  onShift: string | null;
  reasons: { real: string[]; false_alarm: string[] };
  other: string;
  events: SessionEvent[];
  /** Resolves to null when written, else to the server's sentence. */
  close: (card: string, what: "real" | "false_alarm" | "confirm" | "not_right", reason: string, note: string) => Promise<string | null>;
  changeName: () => void;
  /** Ask a model for the report text of a card; it rejects with the server's sentence. */
  draft: (card: string) => Promise<ReportDraft>;
}

interface Props {
  panel: PanelState;
  closing: ClosingProps;
  run: string;
  images: boolean;
  nearbyMinutes: number;
  /** The card that "Next alert" of a closed card opens (the first strip of the queue), or null when none is waiting. */
  next: { card: string; text: string } | null;
  onOpen: (card: string) => void;
  /** Where the card takes the stage alone: the button that goes back to the queue. null where the queue stands beside the panel. */
  onBack: (() => void) | null;
  /** The queue stands beside the panel: the panel scrolls inside and the close form's buttons sit in a bar under its body. */
  inside: boolean;
  onAcknowledge: () => void;
  /** The card the guard last acknowledged (the button or the key A); this panel clears it once the card is acknowledged. */
  acknowledged: RefObject<string | null>;
}

const CHANGES_FACTS = ["acknowledged", "closed", "reopened"];

/** The alert panel: one card, every word of it from the state function. The panel of a card is made new for each card. */
export function Panel({ panel, closing, run, images, nearbyMinutes, next, onOpen, onBack, inside, onAcknowledge, acknowledged }: Props) {
  const card = panel.card;
  const [form, setForm] = useState<Form | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  // set when the guard's own answer closed this card: the panel then goes to its top and the focus to the "Closed by" line
  const [justClosed, setJustClosed] = useState(false);
  const shell = useRef<HTMLElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [bar, setBar] = useState<HTMLDivElement | null>(null);
  const formId = useId();
  const closedLine = useRef<HTMLParagraphElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const mine = closing.events.filter((e) => e.card === card);
  const reopened = mine.some((e) => e.type === "reopened");
  const closedWhat = [...mine].reverse().find((e) => e.type === "closed")?.what ?? null;

  const open = (next: Form) => { setRefusal(null); setForm(next); };
  const answering: Answering = {
    form, refusal, onShift: closing.onShift, reasons: closing.reasons, other: closing.other,
    setWhat: (what) => setForm((f) => (f?.kind === "close" ? { kind: "close", what } : f)),
    openClose: () => open({ kind: "close", what: reopened ? null : "real" }),
    openNotRight: () => open({ kind: "not_right" }),
    confirm: () => {
      setRefusal(null);
      void closing.close(card, "confirm", "", "").then((sentence) => { setRefusal(sentence); if (!sentence) setJustClosed(true); });
    },
    submitClose: async (what, reason, note, same) => {
      const sentence = await closing.close(card, what, reason, note);
      if (sentence) return sentence;
      setForm(null);
      setJustClosed(true);
      if (same && panel.sameCamera) setRefusal(await closing.close(panel.sameCamera, what, reason, note));
      return null;
    },
    submitNotRight: async (why) => {
      const sentence = await closing.close(card, "not_right", why, "");
      if (!sentence) setForm(null);
      return sentence;
    },
    cancel: () => {
      const kind = form?.kind;
      setForm(null);
      // the button that opened the form comes back; the focus goes to it
      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-answer="${kind === "close" ? "close" : "not_right"}"]`)?.focus());
    },
    changeName: closing.changeName,
    formId,
    bar: inside ? bar : null,
  };

  // an answer that is no longer possible (the card was closed, or the replay looks back) closes its form
  const allowed = form?.kind === "close" ? panel.can.close : form?.kind === "not_right" ? panel.can.notRight : true;
  useEffect(() => { if (!allowed) setForm(null); }, [allowed]);

  // C closes or confirms, N says it is not right: only with no field or dialog focused and no answer form open, and only where the button is on
  const live = useRef({ can: panel.can, form, answering });
  live.current = { can: panel.can, form, answering };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      if ((key !== "c" && key !== "n") || !isShortcut(e)) return;
      const { can, form: shown, answering: now } = live.current;
      if (shown) return;
      if (key === "c" && can.confirm) { e.preventDefault(); now.confirm(); }
      else if (key === "c" && can.close) { e.preventDefault(); now.openClose(); }
      else if (key === "n" && can.notRight) { e.preventDefault(); now.openNotRight(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // a card that opens alone on the stage: the page shows the panel's top and the focus goes to its title
  const alone = useRef(onBack !== null);
  useLayoutEffect(() => {
    const heading = titleRef.current;
    if (!alone.current || !heading) return;
    heading.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    if (heading.getBoundingClientRect().bottom > window.innerHeight) shell.current?.scrollIntoView({ block: "start" });
  }, []);

  // after the guard's Acknowledge the focus goes to "Close with a reason", the next step, without scrolling: the panel stays still
  useLayoutEffect(() => {
    if (panel.can.acknowledge || acknowledged.current !== card) return;
    acknowledged.current = null;
    if (panel.mode !== "closed") shell.current?.querySelector<HTMLElement>('[data-answer="close"]')?.focus({ preventScroll: true });
  }, [panel.can.acknowledge, panel.mode, acknowledged, card]);

  // after the guard's own close the panel shows its top: its own scroll when it scrolls inside, the window's when the page scrolls
  useLayoutEffect(() => {
    if (!justClosed || panel.mode !== "closed") return;
    setJustClosed(false);
    closedLine.current?.focus({ preventScroll: true });
    const el = box.current;
    if (!el) return;
    el.scrollTop = 0;
    if (document.documentElement.scrollHeight > window.innerHeight + 1) shell.current?.scrollIntoView({ block: "start" });
  }, [justClosed, panel.mode]);

  const version = mine.filter((e) => CHANGES_FACTS.includes(e.type)).length;
  const reportMode = panel.mode === "closed"
    ? (closedWhat ? { closed: closedWhat } : null)
    : form?.kind === "close" && panel.can.close ? { form: form.what } : null;

  return (
    <article className="detail pane" aria-labelledby="t1" ref={shell}>
      <div className="dbody" ref={box}>
        {onBack && <div className="dback"><button type="button" className="btn auto" onClick={onBack}>Back to the queue</button></div>}
        <div className="dhead">
          <div className="who">
            <span className={`tag ${cellClass(panel.standing)} sc`}><PriorityIcon standing={panel.standing} tag />{panel.word}</span>
            <h2 className="atitle" id="t1" tabIndex={-1} ref={titleRef}>{panel.title}</h2>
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
        {panel.mode === "closed" && panel.closedLine && (
          <ClosedBlock
            line={panel.closedLine} lineRef={closedLine} next={next} onOpen={onOpen}
            report={reportMode && <Report run={run} card={card} mode={reportMode} version={version} draft={closing.draft} />}
          />
        )}
        <div className="two">
          <div className="left">
            <YourPart panel={panel} onAcknowledge={onAcknowledge} answering={answering} />
            <Checked panel={panel} />
          </div>
          <div className="right">
            {reportMode && panel.mode !== "closed" && <Report run={run} card={card} mode={reportMode} version={version} draft={closing.draft} />}
            <Figures panel={panel} run={run} images={images} />
            {panel.rule && <RuleBox rule={panel.rule} />}
            <AlertLog log={panel.log} />
            <Nearby nearby={panel.nearby} minutes={nearbyMinutes} onOpen={onOpen} />
            {panel.suggest && <SuggestRule card={panel.card} suggest={panel.suggest} />}
          </div>
        </div>
      </div>
      {inside && <div className="dbar" ref={setBar} />}
    </article>
  );
}
