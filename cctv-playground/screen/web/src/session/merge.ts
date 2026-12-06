import type { SessionAnswer, Written } from "../api";

/** The session after a call: the lines the server wrote are added after the old ones, and the front and the name are taken when given. */
export function mergeWritten(session: SessionAnswer, answer: Written): SessionAnswer {
  return {
    ...session,
    front: answer.front ?? session.front,
    on_shift: answer.on_shift ?? session.on_shift,
    events: answer.events.length ? [...session.events, ...answer.events] : session.events,
  };
}
