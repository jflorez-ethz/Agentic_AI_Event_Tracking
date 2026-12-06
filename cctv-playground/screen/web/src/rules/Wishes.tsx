import { CanDo, Limit } from "./Pieces";
import type { Overview, Wish } from "./types";

const NEEDS: Record<Wish["needs"], string> = {
  perception: "Needs the perception chain.",
  zones: "Needs a zone drawn on the image.",
};

/** The view at #/rules/wishes: what someone asked for that no rule can do yet, kept as a list for the team. */
export function Wishes({ overview, onAsk }: { overview: Overview; onAsk: () => void }) {
  const wishes = overview.wishes;
  return (
    <div className="split"><div className="wide">
      {wishes.length === 0 ? (
        <section className="card" aria-labelledby="w0" style={{ padding: "28px 24px" }}><h2 id="w0">No wishes yet</h2>
          <p style={{ maxWidth: "68ch" }}>A wish is something a rule cannot do, because the cameras do not look for it: for example &ldquo;detect smoke in the hall&rdquo;. When someone asks the assistant for one, it is written here for the team. A wish is not a rule and changes nothing in the inbox.</p>
          <div className="btns" style={{ marginTop: 12 }}><a className="btn auto" href="#/rules/new/1" onClick={onAsk}>Describe the site to the assistant</a></div></section>
      ) : (
        <section className="card" aria-labelledby="w1"><h2 id="w1">Wishes for the team</h2>
          <ul className="ul">
            {wishes.map((wish, i) => (
              <li key={i}>&ldquo;{wish.text}&rdquo; <span className="sub">{NEEDS[wish.needs]}</span></li>
            ))}
          </ul>
          <p style={{ maxWidth: "68ch", marginTop: 8 }}>A wish is not a rule and changes nothing in the inbox.</p>
          <div className="btns" style={{ marginTop: 12 }}><a className="btn auto" href="#/rules/new/1" onClick={onAsk}>Describe the site to the assistant</a></div></section>
      )}
    </div><div className="side">
      <CanDo />
      <Limit />
    </div></div>
  );
}
