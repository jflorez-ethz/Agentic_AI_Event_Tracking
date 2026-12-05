import type { ReactElement } from "react";
import type { Mark } from "../state/types";
import { Cross, Dash, Ring, Tick } from "../ui/Icon";

/** The icon of a check's mark: tick, cross, ring, dash. */
export const MARK_ICON: Record<Mark, () => ReactElement> = {
  found: () => <Tick />, nothing: () => <Cross />, not_checked: () => <Ring />, none: () => <Dash />,
};

/** What a screen reader hears after the word, so the icon is not the only carrier of the meaning. */
export const MARK_SR: Record<Mark, string> = {
  found: ", found", nothing: ", checked, nothing found", not_checked: ", not checked", none: ", nothing to check",
};
