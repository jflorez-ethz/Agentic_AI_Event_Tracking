// What the screen remembers in this browser. Every call is safe when the storage is not there or refuses.
export type Key = "gs.theme" | "gs.images" | "gs.sound" | "gs.bar";

export function remember(key: Key, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // no storage: the choice lasts until the page is closed
  }
}

export function recall(key: Key, fallback: string): string {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}
