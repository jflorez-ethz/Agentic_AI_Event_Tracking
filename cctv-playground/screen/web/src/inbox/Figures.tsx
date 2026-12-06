import { useEffect, useState } from "react";
import type { PanelState } from "../state/types";
import { placeholderWords, reasonOfFailure } from "../ui/placeholder";

type Item = PanelState["figures"]["still"];

/** The footage has no sound. The captions rule wants a captions track, so the browser makes one: a single cue that says so. */
const NO_SOUND = "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nThis recording has no sound.\n";

function Captions() {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    const url = URL.createObjectURL(new Blob([NO_SOUND], { type: "text/vtt" }));
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, []);
  return src === null ? null : <track kind="captions" srcLang="en" label="No sound" default src={src} />;
}

function Words({ text }: { text: string }) {
  return <div className="ph" style={{ aspectRatio: "auto", minHeight: 96 }}>{text}</div>;
}

interface FigureProps { item: Item; kind: "still" | "clip"; src: string; images: boolean }

/**
 * One figure: the picture or the clip, or the words that say why there is none. The server is asked only when a file
 * is there. When the file does not show, the server is asked why: its reason, or "unplayable" when it sent the file.
 */
function Figure({ item, kind, src, images }: FigureProps) {
  const [failed, setFailed] = useState<string | null>(null);
  const fail = () => { void reasonOfFailure(src).then(setFailed); };
  let shown;
  if (!images) shown = <Words text={placeholderWords("hidden")} />;
  else if (!item.ok) shown = <Words text={placeholderWords(item.reason)} />;
  else if (failed !== null) shown = <Words text={placeholderWords(failed)} />;
  else if (kind === "still") shown = <div className="shot"><img src={src} alt={item.label} onError={fail} /></div>;
  else shown = <div className="shot"><video src={src} controls preload="none" aria-label={item.label} onError={fail}><Captions /></video></div>;
  return (
    <figure>
      {shown}
      <figcaption><strong>{item.lead}</strong> {item.text}</figcaption>
    </figure>
  );
}

interface Props { panel: PanelState; run: string; images: boolean }

export function Figures({ panel, run, images }: Props) {
  const { figures } = panel;
  const src = (kind: string) => `/api/media/${encodeURIComponent(panel.camera)}?run=${encodeURIComponent(run)}&card=${encodeURIComponent(panel.card)}&kind=${kind}`;
  return (
    <>
      <div className="figs">
        {/* the key makes a new figure of every file, so a failed one is tried again for another card */}
        <Figure key={src("still")} item={figures.still} kind="still" src={src("still")} images={images} />
        <Figure key={src("clip")} item={figures.clip} kind="clip" src={src("clip")} images={images} />
      </div>
      {figures.credit && <p className="fine flush">{figures.credit}</p>}
    </>
  );
}
