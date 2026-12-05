// Every call to the local server goes through this file.

export interface RunSummary {
  id: string;
  name: string;
  line: string;
  start: string;       // ISO site time
  duration_s: number;
  cameras: number;
  cards: number;
  minutes: number;
  rules_on: boolean;
  default: boolean;
}

export interface SourceInfo {
  used: boolean;
  show_images: boolean;
  credit: string;
}

export interface SettingsAnswer {
  runs: RunSummary[];
  sources: Record<string, SourceInfo>;
  start_command: string;
}

export async function getSettings(): Promise<SettingsAnswer> {
  const response = await fetch("/api/settings");
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()) as SettingsAnswer;
}
