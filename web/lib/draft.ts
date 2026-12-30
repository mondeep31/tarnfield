"use client";
import { useEffect, useState } from "react";

const PREFIX = "tarnfield-draft:";
/** State that survives closing a panel, changing page, switching person and reloading, so nothing typed is lost. Kept for this browser tab only. */
export function useDraft<T>(key: string, empty: T): [T, (v: T) => void] {
  const read = () => { try { const s = sessionStorage.getItem(PREFIX + key); return s ? (JSON.parse(s) as T) : empty; } catch { return empty; } };
  const [held, setHeld] = useState(() => ({ key, value: read() }));
  const value = held.key === key ? held.value : read();
  useEffect(() => { if (held.key !== key) setHeld({ key, value: read() }); });
  return [value, (v) => {
    setHeld({ key, value: v });
    try { if (v === empty || v === null) sessionStorage.removeItem(PREFIX + key); else sessionStorage.setItem(PREFIX + key, JSON.stringify(v)); } catch { /* storage is off, so the draft lives in memory only */ }
  }];
}
export function clearDrafts() { try { for (const k of Object.keys(sessionStorage)) if (k.startsWith(PREFIX)) sessionStorage.removeItem(k); } catch { /* storage is off */ } }
/** Remembers in this tab that someone here started a run. The API shows a queued run and a file nobody has prepared the same way. */
export const startedKey = (id: string) => `started:${id}`;
export function markStarted(id: string) { try { sessionStorage.setItem(PREFIX + startedKey(id), "true"); } catch { /* storage is off */ } }
