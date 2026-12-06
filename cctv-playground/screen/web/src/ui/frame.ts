/** A single frame of a clip, as a picture: for the still's place on a card when there is no still (addition 1, item 2). */

export interface Frame { url: string; used: number }

/**
 * Loads the clip in a video that is never on the page, moves it to `seek` seconds when that is inside the clip (else
 * to its first picture), draws that picture once and gives it back as a picture address. The video is let go at once.
 * Fails with the reason when the clip does not load or cannot be drawn.
 */
export function takeFrame(src: string, seek: number | null): { done: Promise<Frame>; cancel(): void } {
  const video = document.createElement("video");
  video.muted = true;
  video.preload = "auto";
  video.playsInline = true;
  let cancelled = false;
  const release = () => { video.removeAttribute("src"); video.load(); };
  const done = new Promise<Frame>((resolve, reject) => {
    let used = 0;
    const draw = () => {
      video.removeEventListener("seeked", draw);
      video.removeEventListener("loadeddata", drawWhenAtStart);
      if (cancelled) return;
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const g = canvas.getContext("2d");
      if (!g || canvas.width === 0) { release(); reject(new Error("no picture")); return; }
      g.drawImage(video, 0, 0);
      release();
      canvas.toBlob((blob) => {
        if (cancelled) return;
        if (blob) resolve({ url: URL.createObjectURL(blob), used }); else reject(new Error("no picture"));
      }, "image/jpeg", 0.9);
    };
    const drawWhenAtStart = () => { if (used === 0) draw(); };
    video.addEventListener("loadedmetadata", () => {
      if (seek !== null && seek > 0 && seek < video.duration) {
        used = seek;
        video.addEventListener("seeked", draw);
        video.currentTime = seek;
      } else {
        video.addEventListener("loadeddata", drawWhenAtStart);
        if (video.readyState >= 2) drawWhenAtStart();
      }
    }, { once: true });
    video.addEventListener("error", () => { release(); if (!cancelled) reject(new Error("the clip did not load")); }, { once: true });
    video.src = src;
  });
  return { done, cancel: () => { cancelled = true; release(); } };
}
