import type { RecordEvent } from "./types";

const FIRST_PREV = "0".repeat(64);

/** The same sum as `digest` in api/server/record.py, done here so that nobody has to trust the server's answer. */
export async function fingerprint(e: RecordEvent, prev: string): Promise<string> {
  const text = prev + JSON.stringify({ seq: e.seq, at: e.at, actor: e.actor, kind: e.kind, text: e.text, detail: e.detail });
  const sum = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(sum)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Whether each entry still gives its fingerprint and follows from the one before it. */
export async function verify(events: RecordEvent[]): Promise<boolean[]> {
  const out: boolean[] = [];
  for (const [i, e] of events.entries()) {
    const prev = i ? events[i - 1].hash : FIRST_PREV;
    out.push(e.seq === i + 1 && e.prev === prev && e.hash === (await fingerprint(e, prev)));
  }
  return out;
}
