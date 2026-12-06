import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { cellClass, PriorityIcon } from "../inbox/Priority";
import { Captions } from "../inbox/Figures";
import { clock } from "../state/time";
import type { RunModel, ScreenState } from "../state/types";
import { placeholderWords, reasonOfFailure } from "../ui/placeholder";
import { fresh, syncOne, type Memo, type Note } from "./sync";
import { bestGrid, tileAlert, tileNotes, tiles, type Grid, type TileFacts } from "./wall";

/** What the Cameras view needs of the replay. */
export interface WallReplay { now: number; playing: boolean; speed: number; looking: boolean; exactNow(): number }

const STEPS = (speed: number) => `Shown in steps: this browser cannot play it smoothly at ${speed} times.`;
const GAP = 10;
/** The stage's padding (app.css: 12 px above and below, 16 px at the sides). */
const PAD_Y = 24, PAD_X = 32;
/** Below this the pictures are too small for a wall that fits the window: the tiles flow and the page scrolls. */
const MIN_VIDEO = 90, MIN_WIDTH = 900;

/**
 * The height the words of a tile take at a tile width: its head (about 200 px of text), its alert line (about 300 px:
 * the tag, the title and the card), its credit line (about 6 px a character at 12.5 px), the gaps, padding and border.
 */
function reserveFor(credit: number) {
  return (tileWidth: number) => {
    const inner = Math.max(40, tileWidth - 18);
    const lines = (px: number) => Math.ceil(px / inner);
    return lines(200) * 20 + 26 + (lines(300) - 1) * 19 + lines(credit * 6) * 17 + 3 * 4 + 13 + 4;
  };
}

/**
 * The grid that fits the window without scrolling, or null when the pictures would be too small (the tiles then flow).
 * The stage is the window less the header, the bands and the replay bar (`box`'s children but `main`).
 */
export function useWallFit(box: RefObject<HTMLElement | null>, count: number, credit: number): Grid | null {
  const [grid, setGrid] = useState<Grid | null>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const frame = () => Array.from(el.children).filter((c) => c.tagName !== "MAIN" && getComputedStyle(c).position !== "fixed");
    const measure = () => {
      const main = el.querySelector("main");
      const width = (main?.clientWidth ?? window.innerWidth) - PAD_X;
      const height = window.innerHeight - frame().reduce((sum, c) => sum + c.getBoundingClientRect().height, 0) - PAD_Y;
      const g = bestGrid(count, width, height, GAP, reserveFor(credit));
      const fits = window.innerWidth >= MIN_WIDTH && g.videoHeight >= MIN_VIDEO;
      setGrid((was) => (fits ? (was && was.cols === g.cols && was.rows === g.rows ? was : g) : null));
    };
    const sizes = new ResizeObserver(measure);
    const watch = () => { sizes.disconnect(); frame().forEach((c) => sizes.observe(c)); measure(); };
    const added = new MutationObserver(watch);
    added.observe(el, { childList: true });
    window.addEventListener("resize", measure);
    watch();
    return () => { sizes.disconnect(); added.disconnect(); window.removeEventListener("resize", measure); };
  }, [box, count, credit]);
  return grid;
}

interface TileProps {
  model: RunModel; state: ScreenState; facts: TileFacts; src: string; images: boolean; at: string; note: Note; speed: number;
  t: number; onOpen: (card: string) => void; attach: (id: string, el: HTMLVideoElement | null) => void; onLoaded: () => void;
}

function Tile({ model, state, facts, src, images, at, note, speed, t, onOpen, attach, onLoaded }: TileProps) {
  const [failed, setFailed] = useState<string | null>(null);
  const alert = tileAlert(state, facts.id);
  const video = facts.video;
  const reason = !images ? "hidden" : failed ?? (video && video.ok ? null : video?.reason ?? "missing");
  const lines = [...tileNotes(model, state, facts.id, reason === null ? video : null, t)];
  if (reason === null && note === "steps") lines.push(STEPS(speed));
  const ref = useCallback((el: HTMLVideoElement | null) => attach(facts.id, el), [attach, facts.id]);
  return (
    <li className={`tile${alert ? ` has ${cellClass(alert.standing)}` : ""}`}>
      <div className="thead">
        <strong>{facts.id}</strong>
        <span className="tarea">{facts.area}</span>
        <span className="tclock num" aria-hidden="true">{at}</span>
      </div>
      <div className="talert">
        {alert ? (
          <>
            <span className={`tag ${cellClass(alert.standing)} sc`}><PriorityIcon standing={alert.standing} tag />{alert.word}</span>
            <button className="open" aria-label={`${alert.label}, ${alert.word}. Opens it in the Inbox`} onClick={() => onOpen(alert.card)}>{alert.title}</button>
            <span className="cid num">{alert.card}{alert.more > 0 && `, and ${alert.more} more`}</span>
          </>
        ) : <span className="tnone">No open alert.</span>}
      </div>
      <div className="view">
        {reason === null ? (
          <video ref={ref} src={src} muted playsInline preload="auto" disablePictureInPicture aria-label={`${facts.id} ${facts.area}, the camera's own recording`}
            onLoadedMetadata={onLoaded} onError={() => { void reasonOfFailure(src).then(setFailed); }}><Captions /></video>
        ) : <div className="ph">{placeholderWords(reason, "tile")}</div>}
      </div>
      {lines.map((line) => <p key={line} className="tnote">{line}</p>)}
      {facts.credit && <p className="fine flush tcredit">{facts.credit}</p>}
    </li>
  );
}

interface Props {
  model: RunModel; state: ScreenState; run: string; images: boolean; replay: WallReplay;
  box: RefObject<HTMLElement | null>; onFit: (fit: boolean) => void; onOpen: (card: string) => void;
}

/**
 * Every camera of the run at the replay time, like a wall of monitors. Each tile's video follows the replay clock
 * (sync.ts): Play, Pause, the speeds, a jump and looking back move every tile together. Videos have no sound.
 */
export function Cameras({ model, state, run, images, replay, box, onFit, onOpen }: Props) {
  const list = useMemo(() => tiles(model), [model]);
  const credit = useMemo(() => list.reduce((most, f) => Math.max(most, f.credit?.length ?? 0), 0), [list]);
  const grid = useWallFit(box, list.length, credit);
  useLayoutEffect(() => { onFit(grid !== null); }, [grid, onFit]);
  useEffect(() => () => onFit(false), [onFit]);

  const players = useRef(new Map<string, { el: HTMLVideoElement; memo: Memo }>());
  const [notes, setNotes] = useState<Record<string, Note>>({});
  const notesNow = useRef(notes);
  notesNow.current = notes;
  const want = useRef({ playing: false, speed: 1 });
  want.current = { playing: replay.playing && !replay.looking, speed: replay.speed };
  const starts = useMemo(() => new Map(list.map((f) => [f.id, f.video?.start ?? 0])), [list]);

  const exactNow = replay.exactNow;
  const tick = useCallback(() => {
    const t = exactNow(), now = performance.now();
    let changed: Record<string, Note> | null = null;
    players.current.forEach((p, id) => {
      const r = syncOne(p.el, { at: t - (starts.get(id) ?? 0), ...want.current }, p.memo, now);
      p.memo = r.memo;
      if ((notesNow.current[id] ?? null) !== r.note) changed = { ...(changed ?? notesNow.current), [id]: r.note };
    });
    if (changed) { notesNow.current = changed; setNotes(changed); }
  }, [exactNow, starts]);

  // every 200 ms, and at once when the replay plays, pauses, changes speed, jumps or looks back
  useEffect(() => {
    tick();
    const timer = window.setInterval(tick, 200);
    return () => window.clearInterval(timer);
  }, [tick, replay.playing, replay.speed, replay.looking, replay.now, images]);

  const attach = useCallback((id: string, el: HTMLVideoElement | null) => {
    if (el) players.current.set(id, { el, memo: fresh() });
    else players.current.delete(id);
  }, []);

  const src = (camera: string) => `/api/media/${encodeURIComponent(camera)}?run=${encodeURIComponent(run)}&kind=camera`;
  const at = clock(model, replay.now);
  const style = grid ? { gridTemplateColumns: `repeat(${grid.cols}, minmax(0, 1fr))`, gridTemplateRows: `repeat(${grid.rows}, minmax(min-content, 1fr))` } : undefined;
  return (
    <main className="stage cams">
      <h1 className="sr">Cameras</h1>
      <p className="sr">Every camera of this run at the replay time, {at}. The videos have no sound. A camera with an open alert has a button that opens it in the Inbox.</p>
      <ul className="wall" aria-label="Cameras" style={style}>
        {list.map((facts) => (
          <Tile key={`${run}:${facts.id}`} model={model} state={state} facts={facts} src={src(facts.id)} images={images} at={at}
            note={notes[facts.id] ?? null} speed={replay.speed} t={replay.now} onOpen={onOpen} attach={attach} onLoaded={tick} />
        ))}
      </ul>
    </main>
  );
}
