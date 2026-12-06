import { Fragment } from "react";

const NUMBER = /((?<![\w-])\d[\d:.]*(?: min)?(?: \d+ s)?(?: s)?)/g;

/** A sentence with its times and spans in the number style (the same figures width), as the artboards set them. */
export function Nums({ text }: { text: string }) {
  return <>{text.split(NUMBER).map((part, i) => (i % 2 ? <span key={i} className="num">{part}</span> : <Fragment key={i}>{part}</Fragment>))}</>;
}
