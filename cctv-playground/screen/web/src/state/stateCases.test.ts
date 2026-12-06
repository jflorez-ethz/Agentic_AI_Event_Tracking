// The server and the screen must agree on what a card is. The cases are written by the server
// (screen/tools/make_fixtures.py, with actions.card_state); here the same session lines go to stateAt.
import { describe, expect, test } from "vitest";
import noR001 from "./fixtures/base-r001-off.json";
import midrun from "./fixtures/base-r004-midrun.json";
import r004 from "./fixtures/base-r004-start.json";
import base from "./fixtures/base-starter.json";
import neverSeen from "./fixtures/never-seen.json";
import cases from "./fixtures/state-cases.json";
import { stateAt } from "./stateAt";
import { toS } from "./time";
import type { RunModel, SessionEvent } from "./types";

const models: Record<string, RunModel> = {
  "base-starter.json": base as unknown as RunModel, "base-r001-off.json": noR001 as unknown as RunModel,
  "base-r004-start.json": r004 as unknown as RunModel, "base-r004-midrun.json": midrun as unknown as RunModel,
  "never-seen.json": neverSeen as unknown as RunModel,
};

interface Case {
  name: string; fixture: string; events: SessionEvent[]; at: string;
  cards: Record<string, { open: string[]; pending: string[]; standing: string | null; acknowledged: boolean; closed: boolean }>;
}

describe("the server and the screen agree on every card", () => {
  test("there are cases", () => expect((cases as unknown as Case[]).length).toBeGreaterThanOrEqual(15));

  for (const c of cases as unknown as Case[]) {
    test(c.name, () => {
      const model = models[c.fixture];
      const state = stateAt(model, c.events, toS(model, c.at));
      expect(Object.keys(state.cards).sort()).toEqual(Object.keys(c.cards).sort()); // the same cards are on screen
      for (const [id, said] of Object.entries(c.cards)) {
        const now = state.cards[id];
        expect([id, now.open, now.pending, now.bay === "closed", now.acknowledged !== null])
          .toEqual([id, said.open, said.pending, said.closed, said.acknowledged]);
        if (!said.closed) expect([id, now.standing]).toEqual([id, said.standing]);
        // what the guard sees follows: an acknowledged card is in the second bay, any other open card in the first
        expect(now.bay).toBe(said.closed ? "closed" : said.acknowledged ? "ack" : "open");
      }
    });
  }
});
