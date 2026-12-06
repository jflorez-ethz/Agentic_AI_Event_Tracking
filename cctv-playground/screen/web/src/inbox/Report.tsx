import { useEffect, useId, useState } from "react";
import { getReportFacts, type ReportDraft, type ReportFacts } from "../api";
import { Busy, Chevron, Cross, Tick } from "../ui/Icon";
import { draftFailure } from "./closing";

interface Props {
  run: string;
  card: string;
  /** The close form is open with this answer chosen (null: none yet), or the card is closed and this is what it was. */
  mode: { form: "real" | "false_alarm" | null } | { closed: string };
  /** How many lines of this card change the facts (acknowledged, closed, reopened): the facts are asked again when it grows. */
  version: number;
  /** Ask a model for the report text. It goes through the session's queue, so its session line is kept. */
  draft: (card: string) => Promise<ReportDraft>;
}

const NO_REPORT = "No report for a false alarm. Your reason is kept in the shift log.";
const FAILED_AFTER = "The report keeps its facts. You can close the alert now and draft later.";

/** The report draft of a card: facts from the run files, then an optional model-written summary and its checks. */
export function Report({ run, card, mode, version, draft: askDraft }: Props) {
  const closed = "closed" in mode;
  const noReport = closed ? mode.closed !== "real" : mode.form === "false_alarm";
  const drafting = !closed && mode.form === "real";

  const [facts, setFacts] = useState<ReportFacts | null>(null);
  const [factsError, setFactsError] = useState<string | null>(null);
  const [asked, setAsked] = useState(0);                       // asked again after a draft
  const [draft, setDraft] = useState<ReportDraft | null>(null);
  const [running, setRunning] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  // folded while the close form is open (the facts are one long block beside the form), open once the card is closed
  const [open, setOpen] = useState(closed);
  const bodyId = useId();

  useEffect(() => {
    if (noReport) return;
    let live = true;
    getReportFacts(run, card).then(
      (found) => { if (live) { setFacts(found); setFactsError(null); } },
      (err: unknown) => { if (live) setFactsError(err instanceof Error ? err.message : "The report facts could not be read."); },
    );
    return () => { live = false; };
  }, [noReport, run, card, version, asked]);

  if (noReport) {
    return (
      <section className="report" aria-labelledby="r1">
        <h3 id="r1" style={{ marginBottom: 2, fontSize: 17 }}>Report draft</h3>
        <p>{NO_REPORT}</p>
      </section>
    );
  }

  const press = async () => {
    if (running) return;
    setRunning(true);
    setFailure(null);
    try {
      setDraft(await askDraft(card));
      setAsked((n) => n + 1);
    } catch (err) {
      setFailure(err instanceof Error ? err.message : "The report text was not drafted.");
    } finally {
      setRunning(false);
    }
  };

  const shown = draft ?? facts?.draft ?? null;
  const failed = failure === null ? null : draftFailure(failure);
  return (
    <section className="report" aria-labelledby="r1">
      <h3 id="r1" className="rfold">
        <button type="button" aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen((o) => !o)}>
          Report draft <Chevron up={open} />
        </button>
      </h3>
      <div id={bodyId} className="rbody" hidden={!open}>
        {facts && <p className="small sub">{facts.title}. The facts below come from the run files. No model wrote any of it.</p>}
        {factsError && <p className="small" role="alert">{factsError}</p>}
        {facts && (
          <>
            <dl className="kv">
              {facts.fields.map(([label, value]) => (
                <Row key={label} label={label} value={value ?? "Set when you close"} number={label === "Incident id" || label === "First seen (site time)"} />
              ))}
            </dl>
            {(shown || failed || running || drafting) && (
              <div>
                {shown && (
                  <>
                    <h4>Summary, written by the model</h4>
                    <p className="slot">{shown.summary}</p>
                  </>
                )}
                {failed && (
                  <div className="warn" role="alert" style={{ marginTop: 8 }}>
                    <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>
                    <p><strong>{failed.lead}</strong> {failed.rest ? `${failed.rest} ` : ""}{FAILED_AFTER}</p>
                  </div>
                )}
                {running && <p role="status" id="why-draft" className="small" style={{ marginTop: 8 }}><Busy /> The model is writing the report text. This calls a model, about 1 cent.</p>}
                {drafting && (
                  <div className="btns" style={{ marginTop: shown || failed || running ? 8 : 0 }}>
                    <button type="button" className="btn auto" aria-disabled={running ? true : undefined} aria-describedby={running ? "why-draft" : undefined} onClick={press}>
                      {failed ? "Try again" : shown ? "Draft it again" : "Draft the report"}
                    </button>
                    {!failed && (
                      <span className="small sub" style={{ flex: "1 1 240px" }}>
                        {shown ? "About 1 cent each time." : "Optional: draft a summary with the model, about 1 cent."}
                      </span>
                    )}
                  </div>
                )}
              </div>
            )}
            <div>
              <h4>Timeline</h4>
              <dl className="kv times num">
                {facts.timeline.map(([time, what], i) => <Row key={`${time}-${i}`} label={time} value={what} />)}
              </dl>
            </div>
            <div>
              <h4>Context checked</h4>
              {facts.context_checked.map((line) => <p key={line}>{line}</p>)}
            </div>
            <div>
              <h4>Action taken</h4>
              <p>{facts.action ?? (closed ? "No action approved." : "Set when you close: the logged action, or none.")}</p>
            </div>
            {shown && (
              <div>
                <h4>Checks</h4>
                <p>{shown.flags.length ? <Cross /> : <Tick />} {shown.checks}</p>
              </div>
            )}
            <p className="small sub">Reviewed by: {facts.reviewed_by ?? ""}. Draft: needs sign-off by the reviewer.</p>
          </>
        )}
      </div>
    </section>
  );
}

function Row({ label, value, number }: { label: string; value: string; number?: boolean }) {
  return (
    <>
      <dt>{label}</dt>
      <dd className={number ? "num" : undefined}>{value}</dd>
    </>
  );
}
