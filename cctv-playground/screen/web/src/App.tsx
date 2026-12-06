import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { readAddress } from "./address";
import { Header, type View } from "./frame/Header";
import { NamePrompt } from "./frame/NamePrompt";
import { ReplayBar } from "./frame/ReplayBar";
import { Inbox } from "./inbox/Inbox";
import { useReplay } from "./replay/useReplay";
import { useSession } from "./session/useSession";
import { TYPING } from "./ui/typing";
import { recall, remember } from "./settings";
import { stateAt } from "./state/stateAt";
import { clock } from "./state/time";

type Theme = "light" | "dark";

function viewOfHash(hash: string): View {
  if (hash.startsWith("#/log")) return "log";
  if (hash.startsWith("#/rules")) return "rules";
  return "inbox";
}

const STAGE_TITLE: Record<View, string> = { inbox: "Inbox", log: "Shift log", rules: "Site rules" };
const FALLBACK_START_COMMAND = "python -m screen.server";
const REPORT_EVERY_MS = 5000;

function Alert({ children, action, label }: { children: React.ReactNode; action: () => void; label: string }) {
  return (
    <div className="band off" role="alert">
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>
      <p className="msg">{children}</p>
      <div className="acts"><button className="bbtn" onClick={action}>{label}</button></div>
    </div>
  );
}

export function App() {
  // The address is read once, at load.
  const [address] = useState(() => readAddress(window.location.search));
  const session = useSession(address.run);
  const { settings, model, events, started, log, reportFront } = session;
  const [view, setView] = useState<View>(() => viewOfHash(window.location.hash));
  // the address wins over the remembered value
  const [theme, setTheme] = useState<Theme>(() => address.theme ?? (recall("gs.theme", "light") === "dark" ? "dark" : "light"));
  const [images, setImages] = useState(() => recall("gs.images", "on") === "on");
  const [sound, setSound] = useState(() => recall("gs.sound", "on") === "on");
  const [open, setOpen] = useState<string | null>(address.open);
  const [changing, setChanging] = useState(false);

  useEffect(() => {
    const onHash = () => setView(viewOfHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // The replay starts at the server's front, paused; t= in the address moves it there when that is later. Decided once.
  const first = useRef<{ t: number } | null>(null);
  if (model && !first.current) first.current = { t: Math.max(session.front ?? 0, readAddress(window.location.search, model).t ?? 0) };
  const replay = useReplay(model, first.current ?? undefined);
  const front = replay.front;
  const frontNow = useRef(front);
  frontNow.current = front;

  const state = useMemo(
    () => (model ? stateAt(model, events, replay.now, open ?? undefined, replay.front) : null),
    [model, events, replay.now, replay.front, open],
  );
  const atFront = useMemo(
    () => (model && replay.view !== null ? stateAt(model, events, replay.front, open ?? undefined, replay.front) : state),
    [model, events, replay.view, replay.front, open, state],
  );

  // ---- the front goes to the server ----
  const shown = useMemo(() => new Set(events.filter((e) => e.type === "displayed").map((e) => e.card)), [events]);
  // as soon as a card is on screen at the front without a displayed line
  useEffect(() => {
    if (started && model?.cards.some((c) => c.appears_at <= front && !shown.has(c.id))) reportFront(front);
  }, [started, model, front, shown, reportFront, session.front]);
  // on Pause, and when the replay stops by itself at the end
  const wasPlaying = useRef(false);
  useEffect(() => {
    if (wasPlaying.current && !replay.playing) reportFront(frontNow.current);
    wasPlaying.current = replay.playing;
  }, [replay.playing, reportFront]);
  // every 5 seconds while playing
  useEffect(() => {
    if (!replay.playing || !started) return;
    const timer = window.setInterval(() => reportFront(frontNow.current), REPORT_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [replay.playing, started, reportFront]);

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
    log("opened", card, frontNow.current);
  }, [log]);

  const acknowledgeCard = state?.panel?.can.acknowledge ? state.panel.card : null;
  const acknowledge = useCallback(() => { if (acknowledgeCard) log("acknowledged", acknowledgeCard, frontNow.current); }, [acknowledgeCard, log]);
  const acknowledgeNow = useRef(acknowledge);
  acknowledgeNow.current = acknowledge;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "a" || e.ctrlKey || e.altKey || e.metaKey || e.repeat || e.defaultPrevented) return;
      if (e.target instanceof Element && e.target.closest(TYPING)) return;
      if (document.querySelector("[aria-modal='true']")) return;
      acknowledgeNow.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const { close: closeCard, onShift, settings: serverSettings } = session;
  const closing = useMemo(() => ({
    onShift,
    reasons: serverSettings?.reasons ?? { real: [], false_alarm: [] },
    other: serverSettings?.reason_other ?? "",
    events,
    close: (card: string, what: "real" | "false_alarm" | "confirm" | "not_right", reason: string, note: string) =>
      closeCard(card, what, reason, note, frontNow.current),
    changeName: () => setChanging(true),
  }), [onShift, serverSettings, events, closeCard]);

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

  const startCommand = settings?.start_command ?? FALLBACK_START_COMMAND;

  return (
    <div className={`gs ${theme} fit`}>
      {model && state && atFront && (
        <Header
          run={model.run}
          count={state.count}
          runCount={settings?.runs.length ?? 1}
          view={view}
          clock={clock(model, replay.now)}
          onShift={session.onShift}
          onName={() => setChanging(true)}
          images={images}
          sound={sound}
          theme={theme}
          onImages={() => { remember("gs.images", images ? "off" : "on"); setImages(!images); }}
          onSound={() => { remember("gs.sound", sound ? "off" : "on"); setSound(!sound); }}
          onTheme={(t) => { remember("gs.theme", t); setTheme(t); }}
        />
      )}
      {session.down && (
        <Alert action={session.reload} label="Try again">
          <strong>The local server is not answering.</strong> Nothing can be saved or tested until it runs again. Start it on this Mac with <span className="num">{startCommand}</span>, then try again.
        </Alert>
      )}
      {session.error && <Alert action={session.clearError} label="Hide this notice">{session.error}</Alert>}
      {model && state && atFront && (
        <>
          {view === "inbox" ? (
            <Inbox model={model} state={state} onOpen={openCard} onAcknowledge={acknowledge} closing={closing} jumpTo={jumpTo} images={images} />
          ) : (
            <main className="stage"><h1 className="sr">{STAGE_TITLE[view]}</h1></main>
          )}
          <ReplayBar model={model} state={state} atFront={atFront} replay={{ ...replay, jumpTo }} />
        </>
      )}
      {model && !started && <NamePrompt mode="start" onSubmit={startShift} />}
      {model && started && changing && (
        <NamePrompt mode="change" current={session.onShift ?? ""} onSubmit={changeName} onCancel={() => setChanging(false)} />
      )}
    </div>
  );
}
