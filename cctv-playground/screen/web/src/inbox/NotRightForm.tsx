import { useEffect, useRef, useState } from "react";
import { Why } from "../ui/Why";
import type { Answering } from "./closing";

/** The small form of an explained card: why the explanation is not right. The card then moves up as an alert. */
export function NotRightForm({ answering }: { answering: Answering }) {
  const field = useRef<HTMLTextAreaElement>(null);
  const [why, setWhy] = useState("");
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const empty = why.trim() === "";
  const ready = !empty && !busy;

  useEffect(() => { field.current?.focus(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setRefusal(null);
    const sentence = await answering.submitNotRight(why.trim());
    setBusy(false);
    setRefusal(sentence);
  };

  return (
    <form data-keys-off="" className="form" style={{ marginTop: 10 }} aria-label="Not right" onSubmit={submit}>
      <div className="field">
        <label htmlFor="nr">Why is it not right?</label>
        <span className="hint" id="nr-hint">In your own words. It is kept in the shift log.</span>
        <textarea id="nr" ref={field} className="inp" rows={2} value={why} aria-describedby="nr-hint" onChange={(e) => setWhy(e.target.value)} />
      </div>
      {refusal && <p className="hint" role="alert">{refusal}</p>}
      <div className="btns">
        <button type="submit" className="btn main auto" aria-disabled={ready ? undefined : true} aria-describedby={empty ? "why-notright" : undefined}>Treat as an alert</button>
        <button type="button" className="btn auto" onClick={answering.cancel}>Cancel</button>
        {empty && <Why id="why-notright">Write why it is not right first.</Why>}
      </div>
    </form>
  );
}
