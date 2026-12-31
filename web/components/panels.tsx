"use client";
import { useMemo, useState } from "react";
import { SendFiles } from "./send";
import { useUser } from "./shell";
import { useDraft } from "@/lib/draft";
import { REPLIES, fetchReply } from "@/lib/examples";
import { since } from "@/lib/time";
import type { Action, Prepared, Run, Submission } from "@/lib/types";
import { USERS, isUnderwriter, money, quoteBlock } from "@/lib/users";

/** Resolves to "" when it worked, or the message to show beside the control that was used. */
export type Send = (path: string, body?: unknown, method?: string) => Promise<string>;
type Ready = Submission & { prepared: Prepared };
const EXCEPTION = "Exception to the guide"; // The API requires this to quote against a decline
const REASONS: Record<Action, string[]> = {
  quote: ["Within appetite", "Within appetite with conditions", EXCEPTION],
  decline: ["Outside appetite", "Earlier decline not resolved", "Loss history", "Property condition", "Information not provided"],
  refer: ["Over my authority", "Large or open loss", "Earlier decline", "Outside my experience"],
};
export type Draft = { action?: Action; reason: string; note: string; to: string };
export const EMPTY_DRAFT: Draft = { reason: "", note: "", to: "" };
const Wrong = ({ text }: { text: string }) => (text ? <p className="error" role="alert">{text}</p> : null);

export function DecisionForm({ s, send, draft, setDraft: save }: { s: Ready; send: Send; draft: Draft; setDraft: (d: Draft) => void }) {
  const user = useUser();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const setDraft = (d: Draft) => { setProblem(""); save(d); };  // An old error says nothing about a new answer
  const block = quoteBlock(s.tiv, s.prepared.authority, user);
  const higher = USERS.filter((u) => u.limit > user.limit);
  const left = s.prepared.items.filter((i) => i.status !== "acknowledged").length;
  const waiting = draft.action === "quote" && left > 0;
  const missing = waiting ? `Accept ${left} open ${left === 1 ? "item" : "items"} first` : draft.action === "refer" && !draft.to ? "Choose who to refer to" : !draft.reason ? "Choose a reason" : draft.note.trim().length < 10 ? "Say why, in at least 10 characters" : "";
  const off = (a: Action) => (a === "quote" && !!block) || (a === "refer" && !higher.length);
  const label = draft.action === "quote" ? "Record decision to quote" : draft.action === "decline" ? "Record decline" : "Record referral";
  return (
    <form onSubmit={async (e) => {
      e.preventDefault(); if (missing || busy) return;
      setBusy(true); const wrong = await send("/decisions", { ...draft, to: draft.action === "refer" ? draft.to : null }); setBusy(false);
      setProblem(wrong); if (!wrong) setDraft(EMPTY_DRAFT);
    }}>
      <fieldset className="choices"><legend className="sr">Your decision</legend>
        {(["quote", "decline", "refer"] as Action[]).map((a) => (
          <label key={a} className={off(a) ? "off" : undefined}><input type="radio" name="action" disabled={off(a)} checked={draft.action === a} onChange={() => setDraft({ ...draft, action: a, reason: "", to: a === "refer" && higher.length === 1 ? higher[0].name : "" })} />{a[0].toUpperCase() + a.slice(1)}</label>
        ))}
      </fieldset>
      <p className="meta">{block || `Your limit is ${money(user.limit)}.`}</p>
      {draft.action && <>
        <div className="pair">
          {draft.action === "refer" && <label className="field">Refer to<select value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })}><option value="">Choose a person</option>{higher.map((u) => <option key={u.id} value={u.name}>{u.name}</option>)}</select></label>}
          <label className="field">Reason<select value={draft.reason} onChange={(e) => setDraft({ ...draft, reason: e.target.value })}><option value="">Choose a reason</option>{REASONS[draft.action].filter((r) => draft.action !== "quote" || s.prepared.recommendation.action !== "decline" || r === EXCEPTION).map((r) => <option key={r}>{r}</option>)}</select></label>
        </div>
        <label className="field">Why, in your words<textarea id="why" rows={3} value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} /></label>
        <div className="submit"><button className="button primary" disabled={!!missing || busy}>{busy ? "Recording…" : label}</button>{missing && <span className="meta">{missing}</span>}</div>
        <Wrong text={problem} />
      </>}
    </form>
  );
}

type Letter = { picked: string[] | null; text: string | null };
const EMPTY_LETTER: Letter = { picked: null, text: null };

export function Email({ s, send }: { s: Ready; send: Send }) {
  const user = useUser();
  const p = s.prepared, mail = p.email;
  const [draft, save] = useDraft<Letter>(`email:${s.id}:${user.id}`, EMPTY_LETTER);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const setDraft = (d: Letter) => { setProblem(""); save(d); };
  if (mail.sent_by) return <div className="side-pad"><p className="meta">Sent by {mail.sent_by}. This is a simulation, so no email left the system.</p><pre className="letter-text">{mail.body}</pre></div>;
  const items = p.items.filter((i) => i.ask).map((i) => ({ id: i.id, title: i.title, ask: i.ask! }));
  const found = p.findings.filter((f) => f.ask).map((f) => ({ id: f.id, title: f.headline, ask: f.ask! }));
  const every = [...items, ...found];
  // Open items start ticked. So does a finding the agent is sure of and whose quotes are real; the rest are the assistant's call.
  const start = [...items.map((i) => i.id), ...p.findings.filter((f) => f.ask && f.link === "certain" && f.quotes_checked).map((f) => f.id)];
  const picked = draft.picked ?? start;
  const text = draft.text ?? `${mail.intro}\n\n${every.filter((i) => picked.includes(i.id)).map((i, x) => `${x + 1}. ${i.ask}`).join("\n\n")}\n\n${mail.close}`;
  const can = user.role === "Underwriting assistant" && s.status === "assistant";
  const group = (name: string, list: typeof every) => list.length > 0 && (
    <fieldset className="picks" disabled={!can || draft.text !== null}><legend>{name}</legend>
      {list.map((i) => <label key={i.id}><input type="checkbox" checked={picked.includes(i.id)} onChange={(e) => setDraft({ ...draft, picked: e.target.checked ? [...picked, i.id] : picked.filter((x) => x !== i.id) })} /><span>{i.title}</span></label>)}
    </fieldset>
  );
  if (!every.length) return <div className="side-pad"><p>There is nothing to ask the broker.</p></div>;
  return (
    <form className="side-pad" onSubmit={async (e) => {
      e.preventDefault(); if (!picked.length || !text.trim() || busy) return;
      setBusy(true); const wrong = await send("/broker-email", { items: every.map((i) => i.id).filter((x) => picked.includes(x)), body: text }); setBusy(false);
      setProblem(wrong); if (!wrong) setDraft(EMPTY_LETTER);
    }}>
      {!can && <p className="meta">Not sent. An underwriting assistant sends broker emails.</p>}
      {group("Ask about open items", items)}{group("Ask about what the agent found", found)}
      {draft.text !== null && <p className="meta">You edited the message, so the lists are locked. <button type="button" className="link" onClick={() => setDraft({ ...draft, text: null })}>Undo my edits</button></p>}
      <dl className="details letter-head"><dt>To</dt><dd>{mail.to}</dd><dt>Subject</dt><dd>{mail.subject}</dd></dl>
      <label className="field">Message<textarea rows={17} value={text} readOnly={!can} onChange={(e) => setDraft({ picked, text: e.target.value })} /></label>
      {can && <div className="submit"><button className="button primary" disabled={!picked.length || !text.trim() || busy}>{busy ? "Sending…" : "Send to broker"}</button><span className="meta">{picked.length ? "Simulated. No email leaves the system." : "Choose at least one question"}</span></div>}
      <Wrong text={problem} />
    </form>
  );
}

/** Takes the broker's answer. The files join the ones already here and the submission is prepared again. */
export function BrokerReply({ s, done }: { s: Ready; done: (s: Submission) => void }) {
  const user = useUser(), example = REPLIES[s.id];
  const [text, setText] = useDraft<string>(`reply:${s.id}:${user.id}`, "");
  const pasted = useMemo(() => (text.trim() ? [new File([text], "Broker reply.txt", { type: "text/plain" })] : []), [text]);
  return (
    <div className="side-pad reply">
      <p>Add what the broker sent back. The agents then prepare the file again and show what changed.</p>
      {s.prepared.email.body && <details><summary>What was asked</summary><pre className="letter-text">{s.prepared.email.body}</pre></details>}
      <SendFiles replyTo={s.id} label="Add reply" more={pasted} examples={example ? [{ id: s.id, name: example.name }] : []} load={fetchReply} done={(x) => { setText(""); done(x); }}>
        <label className="field">Or paste the broker’s message<textarea rows={5} maxLength={20000} value={text} onChange={(e) => setText(e.target.value)} /></label>
        <p className="meta after">In a message, the agents look for alcohol’s share of receipts, kitchen fire suppression and dust analysis. For other answers, add the document or correct the fact yourself.</p>
      </SendFiles>
    </div>
  );
}

export const running = (r: Run) => r.state === "queued" || r.state === "running";

export function Steps({ run, fallback = [] }: { run: Run; fallback?: Run["steps"] }) {
  const steps = run.steps.length || running(run) ? run.steps : fallback;
  return (
    <ol className="log" aria-live={running(run) ? "polite" : undefined}>
      {steps.map((x, i) => (
        <li key={i} className={x.outcome}><time dateTime={x.at}>{since(steps[0].at, x.at)}</time><div><b>{x.text}</b>{x.detail && <p>{x.detail}</p>}</div><span>{x.outcome === "stop" ? "Needs a person" : x.actor}</span></li>
      ))}
      {running(run) && <li className="now"><time /><div><b>{run.state === "queued" ? "Waiting to start" : "Working on the next step…"}</b></div></li>}
    </ol>
  );
}

export function RunAgain({ s, send, label = "Run again", strong }: { s: Submission; send: Send; label?: string; strong?: boolean }) {
  const user = useUser();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  if (s.decisions.length || user.role === "Compliance" || !(user.role === "Underwriting assistant" || isUnderwriter(user))) return null;
  return <><button className={strong ? "button primary" : "link"} disabled={busy || s.run.state === "running"} onClick={async () => { setBusy(true); setProblem(""); setProblem(await send("/runs")); setBusy(false); }}>{busy ? "Starting…" : label}</button><Wrong text={problem} /></>;
}

export function RunLog({ s, send }: { s: Ready; send: Send }) {
  const p = s.prepared, models = [...new Set(p.calls.map((c) => c.model))].join(", ");
  return (
    <div className="side-pad">
      <div className="again"><div>{running(s.run) ? <p className="meta">Preparing this file again. The page shows the earlier version until it is done.</p>
        : <p className="meta">{p.calls.length > 0 && `${p.calls.length} model calls to ${models}. `}Guide {p.guide_version}, authority table {p.authority_version}.</p>}</div><RunAgain s={s} send={send} /></div>
      <Steps run={s.run} fallback={p.steps} />
    </div>
  );
}
