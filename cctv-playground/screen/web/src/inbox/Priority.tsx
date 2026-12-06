import type { StandingNow } from "../state/types";
import { Busy, Diamond, Explained, NotConfirmed, Ring, Triangle } from "../ui/Icon";

/** The icon of a standing. `tag` draws it one pixel or two smaller, as the detail head of the artboards does. */
export function PriorityIcon({ standing, tag = false }: { standing: StandingNow; tag?: boolean }) {
  const flat = tag ? 13 : 14, sheet = tag ? 15 : 16;
  switch (standing) {
    case "high": return <Triangle size={flat} />;
    case "medium": return <Diamond size={flat} />;
    case "explained": return <Explained size={sheet} />;
    case "not_confirmed": return <NotConfirmed size={sheet} />;
    case "checking": return <Busy size={sheet} />;
    case "low": return <Ring size={flat} />;
  }
}

/** The class of the priority cell: `hi`, `me`, or `ex` for everything that is not a sent alert of those two. */
export const cellClass = (standing: StandingNow) => (standing === "high" ? "hi" : standing === "medium" ? "me" : "ex");
