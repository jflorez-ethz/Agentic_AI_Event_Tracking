import { useCallback, useEffect, useState } from "react";
import { getSettings, type SettingsAnswer } from "./api";
import { Header, type View } from "./frame/Header";
import { siteClock } from "./frame/clock";
import { ReplayBar } from "./frame/ReplayBar";
import { recall, remember } from "./settings";

type Theme = "light" | "dark";

function viewOfHash(hash: string): View {
  if (hash.startsWith("#/log")) return "log";
  if (hash.startsWith("#/rules")) return "rules";
  return "inbox";
}

function firstTheme(): Theme {
  const asked = new URLSearchParams(window.location.search).get("theme");
  if (asked === "light" || asked === "dark") return asked;   // the address wins over the remembered value
  return recall("gs.theme", "light") === "dark" ? "dark" : "light";
}

export function App() {
  const [settings, setSettings] = useState<SettingsAnswer | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState<View>(() => viewOfHash(window.location.hash));
  const [theme, setTheme] = useState<Theme>(firstTheme);
  const [images, setImages] = useState(() => recall("gs.images", "on") === "on");
  const [sound, setSound] = useState(() => recall("gs.sound", "on") === "on");

  const load = useCallback(() => {
    setFailed(false);
    getSettings().then(setSettings).catch(() => setFailed(true));
  }, []);

  useEffect(load, [load]);
  useEffect(() => {
    const onHash = () => setView(viewOfHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const run = settings ? (settings.runs.find((r) => r.default) ?? settings.runs[0]) : undefined;

  return (
    <div className={`gs ${theme} fit`}>
      {failed && (
        <div className="band off" role="alert">
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 6v6.5M11 15.4v.8" /></svg>
          <p className="msg"><strong>The local server is not answering.</strong> Nothing can be saved or tested until it runs again. Start it on this Mac with <span className="num">python -m screen.server</span>, then try again.</p>
          <div className="acts"><button className="bbtn" onClick={load}>Try again</button></div>
        </div>
      )}
      {settings && run && (
        <>
          <Header
            run={run}
            runCount={settings.runs.length}
            view={view}
            clock={siteClock(run.start, 0, true)}
            images={images}
            sound={sound}
            theme={theme}
            onImages={() => { remember("gs.images", images ? "off" : "on"); setImages(!images); }}
            onSound={() => { remember("gs.sound", sound ? "off" : "on"); setSound(!sound); }}
            onTheme={(t) => { remember("gs.theme", t); setTheme(t); }}
          />
          <main className="stage">
            <h1 className="sr">Inbox</h1>
          </main>
          <ReplayBar run={run} />
        </>
      )}
    </div>
  );
}
