import { useMemo, useState } from "react";
import { filterLog, shiftLog, type LogFilter, type LogRow } from "../state/shiftLog";
import type { RunModel, SessionEvent } from "../state/types";
import { Busy, Diamond, Explained, NotConfirmed, Ring, Triangle } from "../ui/Icon";

interface Props {
  model: RunModel;
  events: SessionEvent[];
  /** The time the screen shows, in seconds since the run start: the front, or the time looked at. */
  t: number;
  /** A card id was pressed: open that card in the Inbox. */
  onOpen: (card: string) => void;
}

const FILTERS: { key: LogFilter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "alerts", label: "Alerts" },
  { key: "actions", label: "Your actions" },
  { key: "rules", label: "Rule changes" },
  { key: "cameras", label: "Cameras" },
];

function RowIcon({ icon }: { icon: LogRow["icon"] }) {
  switch (icon) {
    case "high": return <Triangle size={12} />;
    case "medium": return <Diamond size={12} />;
    case "low": return <Ring size={12} />;
    case "explained": return <Explained size={14} />;
    case "not_confirmed": return <NotConfirmed size={14} />;
    case "checking": return <Busy size={12} />;
    default: return null;
  }
}

/** The words of a row. A card id that is a card of the model is a link that opens the card. */
function Words({ text, cards, onOpen }: { text: string; cards: Set<string>; onOpen: (card: string) => void }) {
  const parts = text.split(/\b(A-\d{3})\b/);   // the odd places hold the ids
  return (
    <>
      {parts.map((part, i) =>
        i % 2 === 1 && cards.has(part)
          ? <a key={i} href="#/inbox" onClick={() => onOpen(part)}>{part}</a>
          : part)}
    </>
  );
}

/** The view at #/log. Every row comes from shiftLog(): nothing about an alert is written here. */
export function ShiftLog({ model, events, t, onOpen }: Props) {
  const [filter, setFilter] = useState<LogFilter>("all");
  const rows = useMemo(() => shiftLog(model, events, t), [model, events, t]);
  const shown = useMemo(() => filterLog(rows, filter), [rows, filter]);
  const cards = useMemo(() => new Set(model.cards.map((c) => c.id)), [model]);
  return (
    <main className="stage col log">
      <div className="vhead">
        <div>
          <h1>Shift log</h1>
          <p>This session, newest first: what the cameras, the agent and the rules did, what you did, and every rule change. The local server saves it. Reset session clears it.</p>
        </div>
        <div role="group" aria-label="Show" className="filters">
          {FILTERS.map(({ key, label }) => (
            <button key={key} className="chip" aria-pressed={filter === key} onClick={() => setFilter(key)}>{label}</button>
          ))}
        </div>
      </div>
      <p className="small" style={{ color: "var(--on-page)" }}>Camera updates are not listed here. Each card keeps its own in its log.</p>
      <ol className="logt" aria-label="Shift log, newest first">
        <li className="hd" aria-hidden="true"><span>Time</span><span>What kind</span><span>What happened</span><span>Who</span></li>
        {shown.length === 0 && <li className="none">Nothing to show for this filter yet.</li>}
        {shown.map((row, i) => (
          <li key={`${filter}-${shown.length - i}`}>
            <span className="num">{row.at}</span>
            <span className="kind"><RowIcon icon={row.icon} />{row.kind}</span>
            <span className="what">
              {row.lead && <><strong>{row.lead}</strong>{" "}</>}
              <Words text={row.text} cards={cards} onOpen={onOpen} />
            </span>
            <span className="who2">{row.who}</span>
          </li>
        ))}
      </ol>
    </main>
  );
}
