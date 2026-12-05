import { useCallback, useEffect, useMemo, useState } from "react";
import { getSession, getSettings, type SessionAnswer, type SettingsAnswer } from "./api";
import { readAddress } from "./address";
import { Header, type View } from "./frame/Header";
import { ReplayBar } from "./frame/ReplayBar";
import { Inbox } from "./inbox/Inbox";
import { useReplay } from "./replay/useReplay";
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

export function App() {
  // The address is read once, at load.
  const [address] = useState(() => readAddress(window.location.search));
  const [settings, setSettings] = useState<SettingsAnswer | null>(null);
  const [session, setSession] = useState<SessionAnswer | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState<View>(() => viewOfHash(window.location.hash));
  // the address wins over the remembered value
  const [theme, setTheme] = useState<Theme>(() => address.theme ?? (recall("gs.theme", "light") === "dark" ? "dark" : "light"));
  const [images, setImages] = useState(() => recall("gs.images", "on") === "on");
  const [sound, setSound] = useState(() => recall("gs.sound", "on") === "on");
  const [open, setOpen] = useState<string | null>(address.open);

  const load = useCallback(() => {
    setFailed(false);
    getSettings()
      .then(async (found) => {
        const run = address.run ?? (found.runs.find((r) => r.default) ?? found.runs[0])?.id;
        setSettings(found);
        setSession(await getSession(run));
      })
      .catch(() => setFailed(true));
  }, [address.run]);

  useEffect(load, [load]);
  useEffect(() => {
    const onHash = () => setView(viewOfHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const model = session?.model ?? null;
  const start = useMemo(() => ({ t: model ? (readAddress(window.location.search, model).t ?? undefined) : undefined }), [model]);
  const replay = useReplay(model, start);

  const events = session?.events;
  const state = useMemo(
    () => (model && events ? stateAt(model, events, replay.now, open ?? undefined, replay.front) : null),
    [model, events, replay.now, replay.front, open],
  );
  const atFront = useMemo(
    () => (model && events && replay.view !== null ? stateAt(model, events, replay.front, open ?? undefined, replay.front) : state),
    [model, events, replay.view, replay.front, open, state],
  );

  const openCard = useCallback((card: string) => {
    setOpen(card);
    const url = new URL(window.location.href);
    url.searchParams.set("open", card);
    window.history.replaceState(null, "", url);
  }, []);

  return (
    <div className={`gs ${theme} fit`}>
      {failed && (
        <div className="band off" role="alert">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>
          <p className="msg"><strong>The local server is not answering.</strong> Nothing can be saved or tested until it runs again. Start it on this Mac with <span className="num">python -m screen.server</span>, then try again.</p>
          <div className="acts"><button className="bbtn" onClick={load}>Try again</button></div>
        </div>
      )}
      {settings && model && state && atFront && (
        <>
          <Header
            run={model.run}
            count={state.count}
            runCount={settings.runs.length}
            view={view}
            clock={clock(model, replay.now)}
            images={images}
            sound={sound}
            theme={theme}
            onImages={() => { remember("gs.images", images ? "off" : "on"); setImages(!images); }}
            onSound={() => { remember("gs.sound", sound ? "off" : "on"); setSound(!sound); }}
            onTheme={(t) => { remember("gs.theme", t); setTheme(t); }}
          />
          {view === "inbox" ? (
            <Inbox model={model} state={state} onOpen={openCard} jumpTo={replay.jumpTo} images={images} />
          ) : (
            <main className="stage"><h1 className="sr">{STAGE_TITLE[view]}</h1></main>
          )}
          <ReplayBar model={model} state={state} atFront={atFront} replay={replay} />
        </>
      )}
    </div>
  );
}
