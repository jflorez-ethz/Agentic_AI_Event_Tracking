import type { PanelState } from "../state/types";

/** "Is this normal here?": the way from an alert to a new rule (step 10 builds the page it opens). */
export function SuggestRule({ card, suggest }: { card: string; suggest: NonNullable<PanelState["suggest"]> }) {
  return (
    <section aria-labelledby="s1">
      <h3 id="s1">Is this normal here?</h3>
      <p>If this is expected at this place and time, a site rule can mark later alerts like it as explained. A rule is tested on the recorded alerts before anyone switches it on.</p>
      <a className="btn" href={`#/rules/new/1?from=${encodeURIComponent(card)}`}>Suggest a rule from this alert<span aria-hidden="true">Site rules</span></a>
      <p className="fine">{suggest.fine}</p>
    </section>
  );
}
