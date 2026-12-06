import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { RunSummary } from "./api";
import { readAddress, readLook } from "./address";
import { Cameras } from "./cameras/Cameras";
import { Bands } from "./frame/Bands";
import { Header, type View } from "./frame/Header";
import { NamePrompt } from "./frame/NamePrompt";
import { ReplayBar } from "./frame/ReplayBar";
import { ResetDialog } from "./frame/ResetDialog";
import { playTone } from "./frame/sound";
import { Inbox } from "./inbox/Inbox";
import { ShiftLog } from "./log/ShiftLog";
import { Rules } from "./rules/Rules";
import { useReplay } from "./replay/useReplay";
import { useSession } from "./session/useSession";
import { useSideBySide } from "./ui/layout";
import { useSteadyStage } from "./ui/steady";
import { isShortcut } from "./ui/typing";
import { recall, remember } from "./settings";
import { stateAt } from "./state/stateAt";
import { clock } from "./state/time";
import type { CameraNote, NewHigh, RunModel } from "./state/types";

type Theme = "light" | "dark";

function viewOfHash(hash: string): View {
  if (hash.startsWith("#/log")) return "log";
  if (hash.startsWith("#/rules")) return "rules";
  if (hash.startsWith("#/cameras")) return "cameras";
  return "inbox";
}

const FALLBACK_START_COMMAND = "python -m screen.server";
const REPORT_EVERY_MS = 5000;
const NO_ALERTS: NewHigh[] = [];
const NO_CAMERAS: CameraNote[] = [];
const NO_RUNS: RunSummary[] = [];

export function App() {
  // The address is read once, at load. The run can change later, from the run menu.
  const [address] = useState(() => readAddress(window.location.search));
  const [run, setRun] = useState(address.run);
  const session = useSession(run);
  const { settings, model, events, started, log, reportFront } = session;
  const [hash, setHash] = useState(() => window.location.hash);
  const view: View = viewOfHash(hash);
  // the address wins over the remembered value
  const [theme, setTheme] = useState<Theme>(() => address.theme ?? (recall("gs.theme", "light") === "dark" ? "dark" : "light"));
  const [images, setImages] = useState(() => recall("gs.images", "on") === "on");
  const [sound, setSound] = useState(() => recall("gs.sound", "on") === "on");
  const [open, setOpen] = useState<string | null>(address.open);
  // the replay bar: one line or unfolded. The address wins over the remembered value.
  const [bar, setBar] = useState<"folded" | "open">(() => address.bar ?? (recall("gs.bar", "folded") === "open" ? "open" : "folded"));
  const [changing, setChanging] = useState(false);
  const [resetting, setResetting] = useState(false);
  // "Reset session and replay" of a new rule: after the reset the screen goes to the Inbox, to the first alert that rule changes
  const toInbox = useRef<{ rule: string } | null>(null);
  // the reset is done and the new session's model is awaited (`before` is the model that was on screen), then the replay moves
  const [landing, setLanding] = useState<{ rule: string; before: RunModel | null } | null>(null);
  // the card whose strip is shown in the queue, with the focus on it, once the front has reached it
  const [reveal, setReveal] = useState<{ card: string; at: number } | null>(null);
  const modelNow = useRef(model);
  modelNow.current = model;

  useEffect(() => {
    const onHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // The replay of a run starts at the server's front, paused. For the first run of the page t= in the address moves it there when
  // that is later, and look= looks back at that time once the front is known. Decided once for each run.
  const first = useRef<{ run: string; t: number; look: number | null } | null>(null);
  // The sound: one tone when the newest new high alert is later than the last one the tone was played for.
  // What is on screen when the page loads, or when another run is chosen, is not new, so the tone starts from the alerts at the first front.
  const toneFor = useRef<number | null>(null);
  if (model && first.current?.run !== model.run.id) {
    const page = first.current === null;
    first.current = {
      run: model.run.id,
      t: page ? Math.max(session.front ?? 0, readAddress(window.location.search, model).t ?? 0) : session.front ?? 0,
      look: page ? readLook(window.location.search, model) : null,
    };
    toneFor.current = stateAt(model, events, first.current.t).newHigh.reduce((at, n) => Math.max(at, n.at), -1);
  }
  const replay = useReplay(model, first.current ?? undefined);
  const front = replay.front;
  const frontNow = useRef(front);
  frontNow.current = front;
  const looking = replay.view !== null;
  const lookingNow = useRef(looking);
  lookingNow.current = looking;

  const state = useMemo(
    () => (model ? stateAt(model, events, replay.now, open ?? undefined, replay.front) : null),
    [model, events, replay.now, replay.front, open],
  );
  const atFront = useMemo(
    () => (model && replay.view !== null ? stateAt(model, events, replay.front, open ?? undefined, replay.front) : state),
    [model, events, replay.view, replay.front, open, state],
  );

  const newHigh = atFront?.newHigh ?? NO_ALERTS;
  const newest = newHigh.reduce((at, n) => Math.max(at, n.at), -1);
  useEffect(() => {
    if (toneFor.current === null) return;
    if (newest <= toneFor.current) return;
    toneFor.current = newest;                                       // looking back or Sound off: not played, and not played later
    if (!looking && sound) playTone();
  }, [newest, looking, sound]);

  // ---- the front goes to the server ----
  const shown = useMemo(() => new Set(events.filter((e) => e.type === "displayed").map((e) => e.card)), [events]);
  // as soon as a card is on screen at the front without a displayed line
  // (nothing goes to the server while looking back: the report waits for the return to the front)
  useEffect(() => {
    if (started && !looking && model?.cards.some((c) => c.appears_at <= front && !shown.has(c.id))) reportFront(front);
  }, [started, looking, model, front, shown, reportFront, session.front]);
  // on Pause, and when the replay stops by itself at the end
  const wasPlaying = useRef(false);
  useEffect(() => {
    if (wasPlaying.current && !replay.playing && !lookingNow.current) reportFront(frontNow.current);
    wasPlaying.current = replay.playing;
  }, [replay.playing, reportFront]);
  // back at the front after a look: the front is reported once (a no-op when the server already has it)
  const wasLooking = useRef(false);
  useEffect(() => {
    if (wasLooking.current && !looking) reportFront(frontNow.current);
    wasLooking.current = looking;
  }, [looking, reportFront]);
  // every 5 seconds while playing
  useEffect(() => {
    if (!replay.playing || !started) return;
    const timer = window.setInterval(() => reportFront(frontNow.current), REPORT_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [replay.playing, started, reportFront]);

  // a test aid: the replay time with its fraction, to measure how close the camera tiles are to the clock
  const { exactNow } = replay;
  useEffect(() => {
    (window as unknown as { __guardScreenClock?: () => number }).__guardScreenClock = exactNow;
  }, [exactNow]);
  // the Cameras view fits the window (a wall of tiles) or flows (the page scrolls): it says which
  const [wallFit, setWallFit] = useState(false);

  const duration = model?.run.duration_s ?? 0;
  const { jumpTo: moveFront } = replay;
  const jumpTo = useCallback((s: number) => {
    if (!(s > frontNow.current)) return;
    moveFront(s);
    reportFront(Math.min(Math.floor(s), duration));
  }, [moveFront, reportFront, duration]);

  // ---- what the guard does ----
  const openCard = useCallback((card: string) => {
    setOpen(card);
    const url = new URL(window.location.href);
    url.searchParams.set("open", card);
    window.history.replaceState(null, "", url);
    if (!lookingNow.current) log("opened", card, frontNow.current);   // while looking back only the panel changes
  }, [log]);

  // a click on a camera tile with an open alert: that card, opened in the Inbox
  const openFromWall = useCallback((card: string) => {
    window.location.hash = "#/inbox";
    openCard(card);
  }, [openCard]);

  // the queue beside the panel, or the page scrolling as a whole with an open card alone on the stage (ui/layout.ts)
  const screen = useRef<HTMLDivElement>(null);
  const side = useSideBySide(screen);
  // a band that appears or goes above the stage does not move the open alert (ui/steady.ts): the space a band leaves is held here
  const hold = useRef<HTMLDivElement>(null);
  useSteadyStage(screen, hold, view === "inbox" ? state?.panel?.card ?? null : null);

  // "Back to the queue" of a card that took the stage: no card is open
  const closeView = useCallback(() => {
    setOpen(null);
    const url = new URL(window.location.href);
    url.searchParams.delete("open");
    window.history.replaceState(null, "", url);
  }, []);

  const acknowledgeCard = state?.panel?.can.acknowledge ? state.panel.card : null;
  // the card the guard acknowledged (the button or the key A): once it is acknowledged the panel gives the focus to "Close with a reason"
  const acknowledged = useRef<string | null>(null);
  const acknowledge = useCallback(() => {
    if (!acknowledgeCard || lookingNow.current) return;
    acknowledged.current = acknowledgeCard;
    log("acknowledged", acknowledgeCard, frontNow.current);
  }, [acknowledgeCard, log]);
  const acknowledgeNow = useRef(acknowledge);
  acknowledgeNow.current = acknowledge;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "a" || !isShortcut(e)) return;
      acknowledgeNow.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const { close: closeCard, draft: draftCard, reset: resetCard, onShift, settings: serverSettings } = session;
  const closing = useMemo(() => ({
    onShift,
    reasons: serverSettings?.reasons ?? { real: [], false_alarm: [] },
    other: serverSettings?.reason_other ?? "",
    events,
    close: (card: string, what: "real" | "false_alarm" | "confirm" | "not_right", reason: string, note: string) =>
      closeCard(card, what, reason, note, frontNow.current),
    changeName: () => setChanging(true),
    draft: draftCard,
  }), [onShift, serverSettings, events, closeCard, draftCard]);

  const startShift = useCallback(async (name: string) => {
    const refusal = await session.start(name);
    if (refusal === null) replay.play();
    return refusal;
  }, [session, replay]);
  const changeName = useCallback(async (name: string) => {
    const refusal = await session.setName(name, frontNow.current);
    if (refusal === null) setChanging(false);
    return refusal;
  }, [session]);

  // Reset session: the replay stops, the server starts a new session with the same name, and the recording begins again.
  const { restart } = replay;
  const confirmReset = useCallback(async () => {
    replay.pause();
    const before = modelNow.current;
    const refusal = await resetCard();
    if (refusal !== null) return refusal;
    restart();
    toneFor.current = -1;                                           // a new session: its alerts are new again
    setOpen(null);
    const url = new URL(window.location.href);
    url.searchParams.delete("open");
    window.history.replaceState(null, "", url);
    setResetting(false);
    const goal = toInbox.current;
    if (goal) {
      toInbox.current = null;
      window.location.hash = "#/inbox";
      setLanding({ rule: goal.rule, before });
    }
    return null;
  }, [replay, resetCard, restart]);

  const cancelReset = useCallback(() => { toInbox.current = null; setResetting(false); }, []);
  const resetAndReplay = useCallback((rule: string) => { toInbox.current = { rule }; setResetting(true); }, []);

  // The new session's model has the rule on from the start. The replay goes to the card that rule explains first, the way
  // "Next alert" moves the front (the cards before it are shown on the way), and waits there. The card is not opened.
  // A rule that explains no card leaves the replay playing from the start.
  const { pause: pauseAtCard } = replay;
  useEffect(() => {
    if (!landing || !model || model === landing.before) return;
    setLanding(null);
    const cards = model.cards.filter((c) => c.alerts.some((a) => a.path === "rule" && a.rule?.id === landing.rule));
    if (cards.length === 0) return;
    const first = cards.reduce((a, b) => (b.appears_at < a.appears_at ? b : a));
    jumpTo(first.appears_at);
    pauseAtCard();
    setReveal({ card: first.id, at: first.appears_at });
  }, [landing, model, jumpTo, pauseAtCard]);
  // that card's strip is scrolled into view in the queue, inside the window, and the focus goes to its button
  useEffect(() => {
    if (!reveal || view !== "inbox" || front < reveal.at) return;
    const strips = Array.from(document.querySelectorAll<HTMLElement>("main section.board .strip"));
    const button = strips.find((el) => el.querySelector(".cid")?.textContent === reveal.card)?.querySelector<HTMLElement>("button.open");
    if (!button) return;
    setReveal(null);
    button.focus({ preventScroll: true });
    button.scrollIntoView({ block: "center" });
  }, [reveal, view, front, state]);

  // Another run from the menu: the address names it (the other aids go), the card and the look are cleared, and the replay that
  // was left is paused. Its front was already reported. The session of the new run loads, and the view stays.
  const { pause: pauseReplay } = replay;
  const chooseRun = useCallback((id: string) => {
    if (id === run) return;
    pauseReplay();
    setOpen(null);
    const url = new URL(window.location.href);
    url.searchParams.set("run", id);
    for (const key of ["t", "look", "open"]) url.searchParams.delete(key);
    window.history.replaceState(null, "", url);
    setRun(id);
  }, [run, pauseReplay]);

  const setTheBar = useCallback((value: "folded" | "open") => { remember("gs.bar", value); setBar(value); }, []);

  const startCommand = settings?.start_command ?? FALLBACK_START_COMMAND;

  return (
    <div className={`gs ${theme} fit${view === "inbox" ? ` onbox${side ? " side" : ""}` : ""}${view === "cameras" ? ` oncams${wallFit ? " wallfit" : ""}` : ""}`} ref={screen}>
      {model && state && atFront && (
        <Header
          run={model.run}
          count={state.count}
          runs={settings?.runs ?? NO_RUNS}
          onRun={chooseRun}
          view={view}
          clock={clock(model, replay.now)}
          onShift={session.onShift}
          onName={() => setChanging(true)}
          nameOff={looking}
          images={images}
          sound={sound}
          theme={theme}
          onImages={() => { remember("gs.images", images ? "off" : "on"); setImages(!images); }}
          onSound={() => { remember("gs.sound", sound ? "off" : "on"); setSound(!sound); }}
          onTheme={(t) => { remember("gs.theme", t); setTheme(t); }}
        />
      )}
      <Bands
        model={model} down={session.down} error={session.error} startCommand={startCommand}
        onRetry={session.reload} onHideError={session.clearError}
        look={replay.view !== null && replay.view < replay.front ? { view: replay.view, front: replay.front } : null}
        onReturn={replay.returnToFront}
        newHigh={looking ? NO_ALERTS : newHigh} front={front} sound={sound} onOpen={openCard}
        cameras={state?.cameraNotes ?? NO_CAMERAS} onShowCameras={() => setTheBar("open")}
      />
      <div className="hold" aria-hidden="true" ref={hold} />
      {model && state && atFront && (
        <>
          {view === "inbox" ? (
            <Inbox model={model} state={state} onOpen={openCard} onBack={closeView} side={side} onAcknowledge={acknowledge} acknowledged={acknowledged} closing={closing} jumpTo={jumpTo} images={images} />
          ) : view === "log" ? (
            <ShiftLog model={model} events={events} t={replay.now} onOpen={openCard} />
          ) : view === "cameras" ? (
            <Cameras model={model} state={state} run={model.run.id} images={images} box={screen} onFit={setWallFit} onOpen={openFromWall}
              replay={{ now: replay.now, playing: replay.playing, speed: replay.speed, looking, exactNow }} />
          ) : (
            <Rules model={model} hash={hash} front={front} looking={looking} onReturn={replay.returnToFront} onOpen={openCard}
              queue={session.queue} onWritten={session.reload} events={events} onShift={session.onShift} onResetAndReplay={resetAndReplay} />
          )}
          <ReplayBar model={model} state={state} atFront={atFront} replay={{ ...replay, jumpTo }} onReset={() => { toInbox.current = null; setResetting(true); }}
            bar={bar} onBar={() => setTheBar(bar === "open" ? "folded" : "open")} />
        </>
      )}
      {model && started && resetting && <ResetDialog start={clock(model, 0)} onConfirm={confirmReset} onCancel={cancelReset} />}
      {model && !started && <NamePrompt mode="start" onSubmit={startShift} />}
      {model && started && changing && (
        <NamePrompt mode="change" current={session.onShift ?? ""} onSubmit={changeName} onCancel={() => setChanging(false)} />
      )}
    </div>
  );
}
