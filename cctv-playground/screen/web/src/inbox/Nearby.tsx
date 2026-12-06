import type { PanelState } from "../state/types";

interface Props { nearby: PanelState["nearby"]; minutes: number; onOpen: (card: string) => void }

export function Nearby({ nearby, minutes, onOpen }: Props) {
  return (
    <section aria-labelledby="n1">
      <h3 id="n1">Nearby</h3>
      <ul className="near">
        {nearby.lines.map((line) => (
          <li key={line.card}>
            <strong>{line.lead}</strong> {line.text}{" "}
            <a href="#/inbox" onClick={(e) => { e.preventDefault(); onOpen(line.card); }}>Open {line.card}</a>
          </li>
        ))}
        {nearby.last && <li>{nearby.last}</li>}
        {nearby.none && <li>{nearby.none}</li>}
      </ul>
      <p className="fine">Same camera or the next one, within {minutes} minutes. Gap and place only: the screen does not say that two alerts are one event.</p>
    </section>
  );
}
