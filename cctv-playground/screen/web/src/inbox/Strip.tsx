import { Fragment, type ReactElement } from "react";
import type { Check, Mark, SecondPart, Strip as StripData } from "../state/types";
import { Busy, Cross, Dash, Ring, Tick } from "../ui/Icon";
import { PriorityIcon, cellClass } from "./Priority";

const MARK_ICON: Record<Mark, () => ReactElement> = {
  found: () => <Tick />, nothing: () => <Cross />, not_checked: () => <Ring />, none: () => <Dash />,
};
const MARK_SR: Record<Mark, string> = {
  found: ", found", nothing: ", checked, nothing found", not_checked: ", not checked", none: ", nothing to check",
};

/** One part of the second line. A rule's name is a link to the rule. */
function Part({ part }: { part: SecondPart }) {
  const name = part.rule ? `rule ${part.rule}` : null;
  const at = name ? part.text.indexOf(name) : -1;
  if (!part.rule || !name || at < 0) return <>{part.text}</>;
  return <>{part.text.slice(0, at)}<a href={`#/rules/${part.rule}`}>{name}</a>{part.text.slice(at + name.length)}</>;
}

function Rec({ check }: { check: Check }) {
  return (
    <span className="rec">
      <span className="lab">{check.label}{" "}</span>
      {MARK_ICON[check.mark]()}
      <span>{check.word}<span className="sr">{MARK_SR[check.mark]}</span></span>
    </span>
  );
}

interface Props { strip: StripData; onOpen: (card: string) => void }

export function Strip({ strip, onOpen }: Props) {
  const classes = ["strip", "cols", "sc", strip.selected && "sel", strip.dashed && "expl", strip.again && "again"].filter(Boolean).join(" ");
  return (
    <li className={classes}>
      <span className={`pri ${cellClass(strip.standing)}`}><PriorityIcon standing={strip.standing} />{strip.word}</span>
      <span className="w num">
        <strong>{strip.strong}</strong>
        {strip.overdue && <span className="over">Overdue</span>}
        <span className="fact">{strip.fact}</span>
      </span>
      <span className="c"><strong>{strip.camera}</strong><span className="fact">{strip.area}</span></span>
      <span className="t">
        <span className="tl">
          <button className="open" aria-label={strip.label} aria-current={strip.selected ? "true" : undefined} onClick={() => onOpen(strip.card)}>{strip.title}</button>
          <span className="cid num">{strip.card}</span>
        </span>
        <span className="fact two">
          {strip.second.map((part, i) => <Fragment key={part.kind}>{i > 0 && " "}<Part part={part} /></Fragment>)}
        </span>
      </span>
      <span className="recs">
        {strip.cell
          ? <span className="rec one">{strip.cell.busy && <Busy />}<span>{strip.cell.text}</span></span>
          : strip.checks?.map((check) => <Rec key={check.label} check={check} />)}
      </span>
    </li>
  );
}
