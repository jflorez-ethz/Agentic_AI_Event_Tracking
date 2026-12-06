import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, ServerDown, addWish, askAssistant, checkRule, closeCard, dropRule, getRules, resetRules, saveRule, suggestRule, testRule, draftReport, getReportFacts, postEvent, reportFront, resetSession, setOnShift, startSession } from "./api";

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

describe("the calls of the close form and the report", () => {
  it("sends a close, asks for the facts, and sends confirm_paid with a draft", async () => {
    const fetcher = answer(200, { front: "2018-03-11T14:00:40", events: [], report: null });
    vi.stubGlobal("fetch", fetcher);
    await closeCard("r1", "A-009", "real", "Guard sent, handled on site", "", "2018-03-11T14:00:40");
    await getReportFacts("r1", "A-009");
    await draftReport("r1", "A-009");
    const sent = fetcher.mock.calls.map(([url, init]) => [url, (init as RequestInit | undefined)?.method, (init as RequestInit | undefined)?.body && JSON.parse((init as RequestInit).body as string)]);
    expect(sent).toEqual([
      ["/api/cards/A-009/close", "POST", { run: "r1", what: "real", reason: "Guard sent, handled on site", note: "", replay_time: "2018-03-11T14:00:40" }],
      ["/api/cards/A-009/report-facts?run=r1", undefined, undefined],
      ["/api/cards/A-009/report-draft", "POST", { run: "r1", confirm_paid: true }],
    ]);
  });

  it("throws the server's sentence when the close is refused", async () => {
    vi.stubGlobal("fetch", answer(409, { error: "A-009 is already closed." }));
    const error = await closeCard("r1", "A-009", "real", "x", "", "2018-03-11T14:00:40").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("A-009 is already closed.");
  });
});

describe("the report draft", () => {
  it("answers the draft together with the session lines the server wrote for it", async () => {
    const draft = { title: "t", summary: "s", timeline: [], context_checked: [], open_points: [], flags: [], checks: "c",
      front: "2018-03-11T14:00:40", events: [{ type: "report_drafted", replay_time: "2018-03-11T14:00:40", by: "Guard on duty", card: "A-009", flags: 0 }] };
    vi.stubGlobal("fetch", answer(200, draft));
    const got = await draftReport("r1", "A-009");
    expect(got.front).toBe("2018-03-11T14:00:40");
    expect(got.events.map((e) => [e.type, e.card, e.flags])).toEqual([["report_drafted", "A-009", 0]]);
    expect(got.summary).toBe("s");
  });
});

describe("the calls of the site rules", () => {
  it("sends each call to its own route, and a drop as DELETE", async () => {
    const fetcher = answer(200, { events: [], rules: {} });
    vi.stubGlobal("fetch", fetcher);
    await getRules("r1");
    await checkRule("r1", { name: "x" });
    await testRule("r1", { only: "R-001" });
    await testRule("r1", { rule: { name: "x" } });
    await saveRule("r1", { name: "x" }, "2018-03-11T13:59:55");
    await saveRule("r1", { name: "x" }, "2018-03-11T13:59:55", "A-003");
    await dropRule("r1", "R-004", "2018-03-11T13:59:55");
    await resetRules("r1", "2018-03-11T13:59:55");
    await addWish("r1", "Detect smoke", "perception");
    const sent = fetcher.mock.calls.map(([url, init]) => {
      const i = init as RequestInit | undefined;
      return [url, i?.method ?? "GET", i?.body ? JSON.parse(i.body as string) : null];
    });
    expect(sent).toEqual([
      ["/api/rules?run=r1", "GET", null],
      ["/api/rules/check", "POST", { run: "r1", rule: { name: "x" } }],
      ["/api/rules/test", "POST", { run: "r1", only: "R-001" }],
      ["/api/rules/test", "POST", { run: "r1", rule: { name: "x" } }],
      ["/api/rules/save", "POST", { run: "r1", rule: { name: "x" }, replay_time: "2018-03-11T13:59:55" }],
      ["/api/rules/save", "POST", { run: "r1", rule: { name: "x" }, replay_time: "2018-03-11T13:59:55", from_alert: "A-003" }],
      ["/api/rules/R-004?run=r1&replay_time=2018-03-11T13%3A59%3A55", "DELETE", null],
      ["/api/rules/reset", "POST", { run: "r1", replay_time: "2018-03-11T13:59:55" }],
      ["/api/rules/wish", "POST", { run: "r1", text: "Detect smoke", needs: "perception" }],
    ]);
  });

  it("gives the server's own sentence when a rule change is refused", async () => {
    vi.stubGlobal("fetch", answer(409, { error: "This is before the front (13:59:55). Nothing was logged." }));
    await expect(saveRule("r1", {}, "2018-03-11T13:50:00")).rejects.toMatchObject({ status: 409, message: "This is before the front (13:59:55). Nothing was logged." });
  });
});

describe("a rule suggested from an alert", () => {
  it("posts the card and the replay time, and answers the draft", async () => {
    const fetcher = answer(200, { front: null, events: [], rules: {}, rule: { id: "R-004" } });
    vi.stubGlobal("fetch", fetcher);
    const got = await suggestRule("r1", "A-003", "2018-03-11T13:59:55");
    const [url, init] = fetcher.mock.calls[0];
    expect([url, (init as RequestInit).method, JSON.parse((init as RequestInit).body as string)])
      .toEqual(["/api/rules/suggest", "POST", { run: "r1", card: "A-003", replay_time: "2018-03-11T13:59:55" }]);
    expect(got.rule.id).toBe("R-004");
  });

  it("gives the server's sentence when the alert cannot start a rule", async () => {
    vi.stubGlobal("fetch", answer(409, { error: "A-001 is already explained by rule R-001." }));
    await expect(suggestRule("r1", "A-001", "2018-03-11T13:59:55")).rejects.toMatchObject({ status: 409, message: "A-001 is already explained by rule R-001." });
  });
});

describe("only JSON leaves the page (the server refuses a POST or DELETE that is not JSON)", () => {
  it("every call that changes something says content-type application/json, the rule drop included", async () => {
    const fetcher = answer(200, { front: null, events: [], rules: {}, rule: {}, report: null });
    vi.stubGlobal("fetch", fetcher);
    const at = "2018-03-11T13:59:55";
    await startSession("r1", "Guard on duty");
    await resetSession("r1");
    await setOnShift("r1", "Guard on duty", at);
    await reportFront("r1", at);
    await postEvent("r1", "opened", "A-009", at);
    await closeCard("r1", "A-009", "real", "x", "", at);
    await draftReport("r1", "A-009");
    await checkRule("r1", {});
    await testRule("r1", { only: "R-001" });
    await saveRule("r1", {}, at);
    await dropRule("r1", "R-004", at);
    await resetRules("r1", at);
    await addWish("r1", "Detect smoke", "perception");
    await suggestRule("r1", "A-003", at);
    await askAssistant("r1", "hello", at);
    const writes = fetcher.mock.calls.map(([url, init]) => [String(url).split("?")[0], (init as RequestInit).method,
      new Headers((init as RequestInit).headers).get("content-type")]);
    expect(writes).toHaveLength(15);
    for (const [url, method, kind] of writes) expect([url, method, kind]).toEqual([url, method === "DELETE" ? "DELETE" : "POST", "application/json"]);
    expect(writes.filter(([, method]) => method === "DELETE")).toEqual([["/api/rules/R-004", "DELETE", "application/json"]]);
  });
});
