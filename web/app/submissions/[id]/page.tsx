"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { Documents } from "@/components/documents";
import { ValueGap } from "@/components/gap";
import { DecisionForm, EMPTY_DRAFT, Email, RunLog, type Draft, type Send } from "@/components/panels";
import { useUser } from "@/components/shell";
import { api } from "@/lib/api";
import type { Fact, RecordEvent, Source, Submission, User } from "@/lib/types";
import { USERS, isUnderwriter, money } from "@/lib/users";

type Side = null | "document" | "email" | "log";
type Todo = "email" | "ready" | "refer" | "decide" | "record";
const TAG = { conflict: "Conflict", missing: "Missing", late: "Old" };
const STEPS = ["Received", "Checking", "Decision", "Recorded"];
const AT = { assistant: 1, broker: 1, ready: 2, referred: 2, decided: 3 };
const KEY = ["locs", "spk", "ratio", "large", "target"];

/** What each person needs to know and do at each stage. The amount never changes; this does. */
function verdict(s: Submission, user: User): { badge: string; tone: "warn" | "calm"; note?: React.ReactNode; main?: [string, Todo]; other?: [string, Todo] } {
  const last = s.decisions.at(-1);
  const mine = isUnderwriter(user) && s.owner === user.name;
  const gap = { badge: s.finding[1].replace(/\.$/, ""), tone: "warn" as const, note: s.finding[2] as React.ReactNode };
  if (s.status === "decided" && last) return { badge: last.action === "quote" ? "Quoting" : "Declined", tone: "calm", note: <><b>{last.by}:</b> {last.note}</>, main: ["Open the record", "record"] };
  if (user.role === "Compliance") return { ...gap, note: `No decision yet. With ${s.owner}.`, main: ["Open the record", "record"] };
  if (mine && s.status === "referred" && last) return { ...gap, note: <><b>{last.by} referred this to you:</b> {last.note}</>, main: ["Decide", "decide"] };
  if (mine && s.status === "ready") return user.limit < (s.tiv ?? 0)
    ? { ...gap, note: `This is over your ${money(user.limit)} limit.`, main: [`Refer to ${USERS.find((u) => u.limit > user.limit)?.name}`, "refer"] }
    : { ...gap, main: ["Decide", "decide"] };
  if (user.role === "Underwriting assistant" && s.status === "assistant") return { ...gap, main: ["Review email to broker", "email"], other: ["Pass to underwriter", "ready"] };
  if (user.role === "Underwriting assistant" && s.status === "broker") { const n = s.items.filter((i) => i.status === "asked").length; return { ...gap, note: `Waiting on ${s.broker}. ${n} ${n === 1 ? "question" : "questions"} sent.`, main: ["Pass to underwriter", "ready"], other: ["See the email", "email"] }; }
  return { ...gap, note: `With ${s.owner}.` };
}

export default function FilePage() {
  const { id } = useParams<{ id: string }>();
  const user = useUser();
  const { data: s, error, mutate } = useSWR(`/submissions/${id}`, () => api<Submission>(`/submissions/${id}`, user.id), { refreshInterval: (d) => (d?.run.running ? 600 : 0), shouldRetryOnError: false });
  const { data: events, mutate: refreshEvents } = useSWR(`/submissions/${id}/record`, () => api<RecordEvent[]>(`/submissions/${id}/record`, user.id), { shouldRetryOnError: false });
  const [side, setSide] = useState<Side>(null);
  const [source, setSource] = useState<Source>({ doc: "sov", ref: "", marks: [] });
  const [openItem, setOpenItem] = useState("");
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [problem, setProblem] = useState("");
  const opener = useRef<HTMLElement | null>(null);
  const close = () => { setSide(null); opener.current?.focus(); };
  const reveal = (x: Side) => { if (!side) opener.current = document.activeElement as HTMLElement; setSide(x); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !(e.target as HTMLElement).closest("input, textarea, select")) { setSide(null); opener.current?.focus(); } };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, []);
  const send: Send = async (path, body = {}, method = "POST") => {
    setProblem("");
    try { await mutate(await api<Submission>(`/submissions/${id}${path}`, user.id, method, body), { revalidate: false }); refreshEvents(); return true; }
    catch (e) { setProblem((e as Error).message); return false; }
  };
  if (error) return <div className="page"><h1>This file isn’t in the prototype</h1><p>Only Calloway Cold Storage opens for now.</p><p><Link href="/">Back to submissions</Link></p></div>;
  if (!s) return <div className="page"><p className="meta">Loading…</p></div>;

  const show = (x: Source) => { setSource(x); reveal("document"); };
  const Src = ({ list }: { list: Source[] }) => <span className="sources">{list.map((x) => <button key={x.ref} className="link" aria-pressed={side === "document" && source.ref === x.ref} onClick={() => show(x)}>{x.ref}</button>)}</span>;
  const v = verdict(s, user);
  const deciding = isUnderwriter(user) && s.owner === user.name && (s.status === "ready" || s.status === "referred");
  const accepts = deciding && user.limit >= (s.tiv ?? 0);
  const open = s.items.filter((i) => i.status !== "acknowledged").length;
  const count = (r: string) => s.rules.filter((x) => x.result === r).length;
  const go = async (t: Todo) => {
    if (t === "email") return reveal("email");
    if (t === "ready") { if (await send("/ready")) setSide(null); return; }
    if (t === "refer") setDraft({ ...draft, action: "refer", reason: "Over my authority", to: USERS.find((u) => u.limit > user.limit)!.name });
    setTimeout(() => { document.getElementById("decision")?.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); (document.getElementById("why") ?? document.querySelector<HTMLElement>("#decision input:enabled"))?.focus({ preventScroll: true }); }, 30);
  };
  const title = side === "email" ? `Email to ${s.email.to.split(",")[0]}` : side === "log" ? "How agents prepared this" : "Documents";
  return (
    <div className={side ? "work open" : "work"}>
      <div className="page file">
        <nav className="top" aria-label="File"><Link href="/">Submissions</Link>
          <ol className="steps" aria-label="Progress">{STEPS.map((x, i) => <li key={x} className={i < AT[s.status] || s.status === "decided" ? "done" : i === AT[s.status] ? "now" : ""} aria-current={i === AT[s.status] ? "step" : undefined}>{x}</li>)}</ol>
          <span><button className="link" aria-expanded={side === "document"} onClick={() => (side === "document" ? close() : reveal("document"))}>Documents</button><Link href={`/submissions/${s.id}/record`}>Record</Link></span></nav>

        <header className="title">
          <div><p className="muted">{s.insured}</p>
            <h1>{money(s.tiv ?? 0)} insured value <span className={`badge ${v.tone}`}>{v.badge}</span></h1>
            {v.note && <p className="title-note">{v.note}</p>}</div>
          <div className="act">
            {v.other && <button className="button" onClick={() => go(v.other![1])}>{v.other[0]}</button>}
            {v.main && (v.main[1] === "record" ? <Link className="button primary" href={`/submissions/${s.id}/record`}>{v.main[0]}</Link> : <button className={side === "email" && v.main[1] === "email" ? "button" : "button primary"} onClick={() => go(v.main![1])}>{v.main[0]}</button>)}
          </div>
        </header>
        {problem && <p className="error" role="alert">{problem}</p>}

        <dl className="strip">{KEY.map((k) => s.facts.find((f) => f.id === k)!).map((f) => (
          <div key={f.id}><dt>{f.brief!.label}</dt><dd><button className="fig" onClick={() => show(f.sources[0])}>{f.state === "corrected" ? f.value : f.brief!.value}</button></dd></div>
        ))}</dl>

        <div className="two">
          <div>
            <section><h2>{open ? "Open items" : "Open items, all accepted"}</h2>
              <ul className="items">{s.items.map((i) => {
                const on = openItem === i.id;
                return <li key={i.id}>
                  <div className="item"><button aria-expanded={on} onClick={() => { setOpenItem(on ? "" : i.id); if (!on) show(i.sources[0]); }}><em className={i.kind}>{TAG[i.kind]}</em><span>{i.title}</span></button>
                    {i.status === "acknowledged" ? <span className="meta">Accepted</span> : accepts ? <button className="link" aria-label={`Accept as open: ${i.title}`} onClick={() => send(`/items/${i.id}/acknowledge`)}>Accept</button> : <span className="meta">{i.status === "asked" ? "Asked" : i.sources[0].ref.split(",")[0]}</span>}</div>
                  {on && <div className="item-more"><p>{i.detail}</p><Src list={i.sources} /></div>}
                </li>;
              })}</ul></section>

            {deciding && <section id="decision"><h2>Your decision</h2><DecisionForm s={s} send={send} draft={draft} setDraft={setDraft} /></section>}

            <section><h2>Schedule against application</h2><ValueGap onPick={show} /></section>

            <section className="more">
              <details><summary>Appetite guide<span>{count("met")} met · {count("refer")} refer · {count("not met")} not met</span></summary>
                <ul className="rules">{s.rules.map((r) => <li key={r.id}><div><b>{r.title}</b><p className="meta">{r.because} · {r.id}</p></div><span>{r.result === "met" ? "Met" : r.result === "refer" ? "Refer" : "Not met"}</span><Src list={r.sources} /></li>)}</ul></details>
              <details><summary>All facts<span>{s.facts.length} read from the documents</span></summary>
                <dl className="facts">{s.facts.map((f) => <FactRow key={f.id} f={f} can={user.role !== "Compliance" && s.status !== "decided"} send={send} src={<Src list={f.sources} />} />)}<div><dt>Clearance</dt><dd>{s.clearance}</dd></div></dl></details>
            </section>
          </div>

          <div className="rail">
            <section><h2>Recommendation</h2><p><b>{s.recommendation.summary}</b></p>
              <ul className="why">{s.recommendation.because.map((b) => <li key={b.short}><button className="fig" title={`${b.text} ${b.rule ?? ""}`} onClick={() => show(b.sources[0])}>{b.short[0].toUpperCase() + b.short.slice(1)}</button></li>)}</ul>
              <button className="link" onClick={() => reveal("log")}>How agents prepared this</button></section>
            <section><h2>Activity</h2><ol className="activity">{(events ?? []).slice(-5).reverse().map((e) => <li key={e.seq}><p>{e.kind === "Prepared" ? "Agents prepared the file" : e.kind === "Received" ? `Received from ${s.broker}` : e.text}</p><p className="meta">{e.kind === "Prepared" || e.kind === "Received" ? "" : `${e.actor}, `}{e.at.split(", ")[1].slice(0, 5)}</p></li>)}</ol></section>
            <section><h2>Details</h2><dl className="details"><dt>Broker</dt><dd>{s.broker}</dd><dt>Business</dt><dd>{s.business}</dd><dt>Effective</dt><dd>{s.effective}</dd><dt>With</dt><dd>{s.owner}</dd><dt>File</dt><dd>{s.id}</dd></dl></section>
          </div>
        </div>
      </div>

      <aside className="side" hidden={!side} aria-label={title}>
        <div className="side-head"><h2>{title}</h2><button className="close" aria-label="Close panel" onClick={close}><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.6" /></svg></button></div>
        <div className="side-body">
          {side === "document" && <Documents source={source} onPick={setSource} />}
          <div hidden={side !== "email"}><Email s={s} send={send} /></div>
          {side === "log" && <RunLog s={s} send={send} />}
        </div>
      </aside>
    </div>
  );
}

function FactRow({ f, can, send, src }: { f: Fact; can: boolean; send: Send; src: React.ReactNode }) {
  const [value, setValue] = useState<string | null>(null);
  return (
    <div><dt>{f.label}</dt>
      <dd>{value === null ? <>{f.value}{f.state === "conflict" && <i className="dot" role="img" aria-label="Documents disagree" title="Documents disagree" />}
        {can && <button className="link edit" aria-label={`Correct ${f.label}`} onClick={() => setValue(f.state === "missing" ? "" : f.value)}>Correct</button>}
        {f.was && <p className="meta">Was {f.was}. Corrected by {f.by}</p>}
      </> : <form onSubmit={async (e) => { e.preventDefault(); if (await send(`/facts/${f.id}`, { value }, "PATCH")) setValue(null); }}>
        <input aria-label={f.label} autoFocus value={value} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setValue(null)} /><button className="link">Save</button><button type="button" className="link" onClick={() => setValue(null)}>Cancel</button>
      </form>}</dd>{src}</div>
  );
}
