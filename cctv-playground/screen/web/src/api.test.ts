import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, ServerDown, postEvent, reportFront, resetSession, setOnShift, startSession } from "./api";

function answer(status: number, body: unknown) {
  return vi.fn(async (_url: string, _init?: RequestInit) => new Response(typeof body === "string" ? body : JSON.stringify(body), { status }));
}

afterEach(() => vi.unstubAllGlobals());

describe("the calls to the server", () => {
  it("sends each call as JSON to its own route", async () => {
    const fetcher = answer(200, { front: "2018-03-11T13:59:55", events: [] });
    vi.stubGlobal("fetch", fetcher);
    await startSession("r1", "Guard on duty");
    await resetSession("r1");
    await resetSession("r1", "Night guard");
    await setOnShift("r1", "Second guard", "2018-03-11T13:59:55");
    await reportFront("r1", "2018-03-11T13:59:55");
    await postEvent("r1", "acknowledged", "A-009", "2018-03-11T13:59:55");
    const sent = fetcher.mock.calls.map(([url, init]) => [url, (init as RequestInit).method, JSON.parse((init as RequestInit).body as string)]);
    expect(sent).toEqual([
      ["/api/session/start", "POST", { run: "r1", name: "Guard on duty" }],
      ["/api/session/reset", "POST", { run: "r1" }],
      ["/api/session/reset", "POST", { run: "r1", name: "Night guard" }],
      ["/api/session/on-shift", "POST", { run: "r1", name: "Second guard", replay_time: "2018-03-11T13:59:55" }],
      ["/api/session/front", "POST", { run: "r1", replay_time: "2018-03-11T13:59:55" }],
      ["/api/events", "POST", { run: "r1", type: "acknowledged", card: "A-009", replay_time: "2018-03-11T13:59:55" }],
    ]);
  });

  it("throws the server's own sentence and status when a call is refused", async () => {
    vi.stubGlobal("fetch", answer(409, { error: "This is before the front (13:59:55). Nothing was logged." }));
    const error = await postEvent("r1", "opened", "A-009", "2018-03-11T13:50:00").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("This is before the front (13:59:55). Nothing was logged.");
    expect(error.status).toBe(409);
  });

  it("says so in plain words when the refusal has no sentence", async () => {
    vi.stubGlobal("fetch", answer(500, "not json"));
    const error = await reportFront("r1", "2018-03-11T13:59:55").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("The server answered 500.");
  });

  it("throws ServerDown when nothing answers", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const error = await startSession("r1", "x").catch((e) => e);
    expect(error).toBeInstanceOf(ServerDown);
    expect(error).not.toBeInstanceOf(ApiError);
    expect(error.message).toBe("The local server is not answering.");
  });
});
