"use client";
import { useState } from "react";
import { useUser } from "./shell";
import type { Action, Submission } from "@/lib/types";
import { USERS, money } from "@/lib/users";

export type Send = (path: string, body?: unknown, method?: string) => Promise<boolean>;
const REASONS: Record<Action, string[]> = {
  quote: ["Within appetite", "Within appetite with conditions", "Exception to the guide"],
  decline: ["Outside appetite", "Loss history", "Property condition", "Information not provided"],
  refer: ["Over my authority", "Large or open loss", "Outside my experience"],
};
export type Draft = { action?: Action; reason: string; note: string; to: string };
export const EMPTY_DRAFT: Draft = { reason: "", note: "", to: "" };

export function DecisionForm({ s, send, draft, setDraft }: { s: Submission; send: Send; draft: Draft; setDraft: (d: Draft) => void }) {
  const user = useUser();
  const [busy, setBusy] = useState(false);
  const over = user.limit < (s.tiv ?? 0);
  const higher = USERS.filter((u) => u.limit > user.limit);
  const left = s.items.filter((i) => i.status !== "acknowledged").length;
  const waiting = draft.action === "quote" && left > 0;
  const ready = draft.reason && draft.note.trim().length >= 10 && (draft.action !== "refer" || draft.to) && !waiting;
  const off = (a: Action) => (a === "quote" && over) || (a === "refer" && !higher.length);
  const label = waiting ? `Accept ${left} open ${left === 1 ? "item" : "items"} first` : draft.action === "quote" ? "Record decision to quote" : draft.action === "decline" ? "Record decline" : "Record referral";
  return (
    <form onSubmit={async (e) => { e.preventDefault(); setBusy(true); if (await send("/decisions", draft)) setDraft(EMPTY_DRAFT); setBusy(false); }}>
      <fieldset className="choices"><legend className="sr">Your decision</legend>
        {(["quote", "decline", "refer"] as Action[]).map((a) => (
          <label key={a} className={off(a) ? "off" : undefined}><input type="radio" name="action" disabled={off(a)} checked={draft.action === a} onChange={() => setDraft({ ...draft, action: a, reason: "", to: a === "refer" && higher.length === 1 ? higher[0].name : "" })} />{a[0].toUpperCase() + a.slice(1)}</label>
        ))}
      </fieldset>
      <p className="meta">{over ? `You can’t quote this. Your limit is ${money(user.limit)}.` : `Your limit is ${money(user.limit)}.`}</p>
      {draft.action && <>
        <div className="pair">
          {draft.action === "refer" && <label className="field">Refer to<select value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })}><option value="">Choose a person</option>{higher.map((u) => <option key={u.id} value={u.name}>{u.name}</option>)}</select></label>}
          <label className="field">Reason<select value={draft.reason} onChange={(e) => setDraft({ ...draft, reason: e.target.value })}><option value="">Choose a reason</option>{REASONS[draft.action].map((r) => <option key={r}>{r}</option>)}</select></label>
        </div>
        <label className="field">Why, in your words<textarea id="why" rows={3} value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} /></label>
        <button className="button primary" disabled={!ready || busy}>{busy ? "Recording…" : label}</button>
      </>}
    </form>
  );
}

export function Email({ s, send }: { s: Submission; send: Send }) {
  const user = useUser();
  const [picked, setPicked] = useState(() => s.items.map((i) => i.id));
  const [edited, setEdited] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const asks = s.items.filter((i) => picked.includes(i.id));
  const text = edited ?? `${s.email.intro}\n\n${asks.map((i, x) => `${x + 1}. ${i.ask}`).join("\n\n")}\n\n${s.email.close}`;
  if (s.email.sentBy) return <div className="side-pad"><p className="meta">Sent by {s.email.sentBy}. Simulated, nothing left this prototype.</p><pre className="letter-text">{s.email.body}</pre></div>;
  const can = user.role === "Underwriting assistant" && s.status !== "decided";
  return (
    <form className="side-pad" onSubmit={async (e) => { e.preventDefault(); setBusy(true); await send("/broker-email", { items: picked, body: text }); setBusy(false); }}>
      <fieldset className="picks" disabled={!can || edited !== null}><legend>Ask about</legend>
        {s.items.map((i) => <label key={i.id}><input type="checkbox" checked={picked.includes(i.id)} onChange={(e) => setPicked(e.target.checked ? s.items.map((x) => x.id).filter((x) => x === i.id || picked.includes(x)) : picked.filter((x) => x !== i.id))} />{i.title}</label>)}
      </fieldset>
      {edited !== null && <p className="meta">You edited the message, so this list is locked. <button type="button" className="link" onClick={() => setEdited(null)}>Undo my edits</button></p>}
      <label className="field">Message<textarea rows={17} value={text} readOnly={!can} onChange={(e) => setEdited(e.target.value)} /></label>
      {can && <button className="button primary" disabled={!picked.length || busy}>{busy ? "Sending…" : "Send to broker"}</button>}
    </form>
  );
}

export function RunLog({ s, send }: { s: Submission; send: Send }) {
  const { steps, running, total } = s.run;
  return (
    <div className="side-pad">
      <div className="split"><p className="meta">{running ? `Step ${Math.min(steps.length + 1, total)} of ${total}` : "Mock run. No model is called yet."}</p><button className="link" disabled={running} onClick={() => send("/runs")}>Run again</button></div>
      <ol className="log" aria-live="polite">{steps.map((x, i) => (
        <li key={i} className={x.outcome}><time>{x.at.slice(0, 5)}</time><div><b>{x.text}</b><p>{x.detail}</p></div><span>{x.outcome === "stop" ? "Needs a person" : x.actor}</span></li>
      ))}</ol>
    </div>
  );
}
