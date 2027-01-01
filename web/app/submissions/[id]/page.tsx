"use client";
import { Toast } from "@/components/toast";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { Documents, fileSource } from "@/components/documents";
import { ValueGap } from "@/components/gap";
import { BrokerReply, DecisionForm, EMPTY_DRAFT, Email, RunAgain, RunLog, Steps, running, type Draft, type Send } from "@/components/panels";
import { useMedia, useUser } from "@/components/shell";
import { ApiError, api, fetchRecord } from "@/lib/api";
import { startedKey, useDraft } from "@/lib/draft";
import { nameOf, nextFile } from "@/lib/queue";
import { when } from "@/lib/time";
import type { Change, Fact, Finding, Item, Prepared, RecordEvent, Row, Rule, Source, Submission, User } from "@/lib/types";
import { aRole, isUnderwriter, money, quoteBlock, referTo } from "@/lib/users";

type Side = null | "document" | "email" | "log" | "reply";
type Todo = "again" | "email" | "reply" | "ready" | "refer" | "decide" | "record" | "log";
const TAG: Record<Item["kind"], string> = { conflict: "Conflict", missing: "Missing", old: "Old", unverified: "Check" };
const LINK: Record<Finding["link"], [string, string]> = {
  certain: ["Direct", "The same company, place or person is in this file. What it means is for you to judge."],
  likely: ["Likely", "This is probably connected. Nothing proves it yet."],
  possible: ["Possible", "This could be a coincidence. Check before you use it."],
};
const RESULT: Record<Rule["result"], string> = { met: "Met", refer: "Refer", "not met": "Not met", decline: "Decline" };
const STEPS = ["Received", "Checking", "Decision", "Recorded"];
const AT = { preparing: 0, failed: 0, assistant: 1, broker: 1, ready: 2, referred: 2, decided: 3 };
/** One link per place. Several quotes from the same page are highlighted together. */
const places = (list: Source[]) => list.reduce<Source[]>((out, x) => {
  const i = out.findIndex((y) => y.file === x.file && y.label === x.label && y.page === x.page && y.sheet === x.sheet);
  if (i < 0) return [...out, x];
  const y = out[i]; out[i] = { ...y, cells: [...new Set([...y.cells, ...x.cells])], quote: [...new Set([y.quote, x.quote].filter(Boolean))].join("\n") };
  return out;
}, []);
/** Accepting items one by one would fill the list, so a run of them by one person becomes one line. */
const activity = (events: RecordEvent[]) => events.reduce<{ e: RecordEvent; n: number }[]>((out, e) => {
  const last = out.at(-1);
  if (last && e.kind === "Acknowledged" && last.e.kind === "Acknowledged" && last.e.actor === e.actor) out[out.length - 1] = { e, n: last.n + 1 }; else out.push({ e, n: 1 });
  return out;
}, []).slice(-5).reverse();
const guide = (id: string): Source => ({ kind: "guide", file: id, label: `Guide ${id}`, page: null, sheet: null, cells: [], quote: "" });

type View = { badge?: string | null; calm?: boolean; note?: React.ReactNode; main?: [string, Todo]; other?: [string, Todo] };
/** What this person needs to know and do now. The amount and the finding stay the same; this changes. */
function verdict(s: Submission, p: Prepared, user: User): View {
  const last = s.decisions.at(-1), badge = p.badge;
  const mine = isUnderwriter(user) && s.owner === user.name;
  const asks = p.items.some((i) => i.ask) || p.findings.some((f) => f.ask);
  if (s.status === "decided" && last) return { badge: last.action === "quote" ? "Quoting" : "Declined", calm: true, note: <><b>{last.by}:</b> {last.note}</>, main: ["Open the record", "record"] };
  if (running(s.run)) return { badge, note: "This file is being updated. You’re seeing the earlier version until it’s ready.", main: ["See progress", "log"] };
  if (s.status === "failed") return { badge, note: `This file couldn’t be updated, so you’re seeing the earlier version. ${s.run.error ?? ""}`, ...(user.role !== "Compliance" && !s.decisions.length && { main: ["Try again", "again"] as [string, Todo] }) };
  if (user.role === "Compliance") return { badge, note: `No decision yet. With ${s.owner}.`, main: ["Open the record", "record"] };
  if (mine && s.status === "referred" && last) return { badge, note: <><b>{last.by} referred this to you:</b> {last.note}</>, main: ["Decide", "decide"] };
  if (mine && s.status === "ready") return quoteBlock(s.tiv, p.authority, user) && s.tiv !== null && p.recommendation.action !== "decline" && referTo(s.tiv, p.authority, user)
    ? { badge, note: s.tiv > user.limit ? (p.finding.includes(`${money(user.limit)} limit`) ? undefined : `This is over your ${money(user.limit)} limit.`) : `This needs ${aRole(p.authority ?? "Senior underwriter")}.`, main: [`Refer to ${referTo(s.tiv, p.authority, user)!.name}`, "refer"] } : { badge, main: ["Decide", "decide"] };
  if (user.role === "Underwriting assistant" && s.status === "assistant" && s.fit === "outside") return { badge, note: "This is outside the guide, so there’s no need to ask the broker for more first.", main: [`Pass to ${s.goes_to}`, "ready"], ...(asks && { other: ["Review email to broker", "email"] as [string, Todo] }) };
  if (user.role === "Underwriting assistant" && s.status === "assistant") return asks ? { badge, main: ["Review email to broker", "email"], other: [`Pass to ${s.goes_to}`, "ready"] } : { badge, note: s.fit === "complete" ? "Nothing is missing, so the broker can have an answer today." : undefined, main: [`Pass to ${s.goes_to}`, "ready"] };
  if (user.role === "Underwriting assistant" && s.status === "broker") return { badge, note: `Waiting for ${s.broker} to reply.`, main: ["Add broker’s reply", "reply"], other: [`Pass to ${s.goes_to}`, "ready"] };
  return { badge, note: `With ${s.owner}.` };
}

export default function FilePage() {
  const { id } = useParams<{ id: string }>();
  const user = useUser();
  const path = `/submissions/${encodeURIComponent(id)}`;
  const [asked, setAsked] = useDraft(startedKey(id), false);
  const { data: s, error, mutate } = useSWR(path, () => api<Submission>(path, user.id), { refreshInterval: (d) => (!d || !running(d.run) ? 0 : asked || d.run.state === "running" || d.prepared ? 2000 : 15_000), shouldRetryOnError: false });
  const { data: record, mutate: refreshEvents } = useSWR(`${path}/record`, () => fetchRecord(path, user.id), { shouldRetryOnError: false });
  const { data: rows, mutate: refreshRows } = useSWR("/submissions", () => api<Row[]>("/submissions", user.id), { shouldRetryOnError: false });
  const live = s && running(s.run);
  useEffect(() => { if (s && !live) { setAsked(false); refreshEvents(); refreshRows(); } }, [live]);
  const send: Send = async (at, body = {}, method = "POST") => {
    try { await mutate(await api<Submission>(path + at, user.id, method, body), { revalidate: false }); if (at === "/runs") setAsked(true); refreshEvents(); refreshRows(); return ""; }
    catch (e) { if (e instanceof ApiError && e.status === 409) mutate(); return (e as Error).message; }
  };
  if (!s) return !error ? <div className="page"><p className="meta" role="status">Loading…</p></div>
    : <div className="page"><h1>{error.status === 404 ? "There is no such file" : "This file didn’t load"}</h1><p className="after">{error.message}</p><p className="after">{error.status !== 404 && <><button className="link" onClick={() => mutate()}>Try again</button> or </>}<Link href="/">go back to submissions</Link></p></div>;

  const next = rows && nextFile(rows, user, s.id);
  const nav = (documents?: React.ReactNode) => (
    <nav className="top" aria-label="File"><Link href="/">Submissions</Link>
      <ol className="steps" aria-label="Progress">{STEPS.map((x, i) => <li key={x} className={i < AT[s.status] || s.status === "decided" ? "done" : i === AT[s.status] ? "now" : ""} aria-current={i === AT[s.status] ? "step" : undefined}>{x}</li>)}</ol>
      <span>{documents}<Link href={`/submissions/${s.id}/record`}>Record</Link>{next && <Link href={`/submissions/${next.id}`} title={nameOf(next)}>Next file</Link>}</span></nav>
  );
  const replied = (x: Submission) => { setAsked(true); mutate(x, { revalidate: false }); refreshEvents(); refreshRows(); };
  if (!s.prepared) return <Unprepared s={s} asked={asked} nav={nav()} send={send} />;
  return <File key={s.id} s={{ ...s, prepared: s.prepared }} nav={nav} send={send} replied={replied} events={record?.events ?? []} />;
}

/** A file the agents are still reading, or could not read. */
function Unprepared({ s, asked, nav, send }: { s: Submission; asked: boolean; nav: React.ReactNode; send: Send }) {
  const waiting = s.run.state === "queued" && !asked;
  const failed = s.run.state === "failed" || (s.status === "failed" && !running(s.run));
  return (
    <div className="page record file">{nav}
      <header><p className="muted">{s.insured || s.id}{s.broker && `, from ${s.broker}`}</p>
        <h1>{failed ? "This file couldn’t be prepared" : waiting ? "Not prepared yet" : "Agents are reading this file"}</h1>
        <p className="title-note">{failed ? s.run.error || "Something went wrong. Try again." : waiting ? "Start when you’re ready. It takes up to a minute." : "This takes up to a minute, and the file opens here when it’s ready. You can leave this page."}</p></header>
      {(failed || waiting) && <div className="after"><RunAgain s={s} send={send} label={failed ? "Try again" : "Prepare this file"} strong /></div>}
      {(s.run.steps.length > 0 || !(failed || waiting)) && <section><h2>{failed ? "What was done" : "Progress"}</h2><Steps run={s.run} /></section>}
    </div>
  );
}

function File({ s, nav, send, replied, events }: { s: Submission & { prepared: Prepared }; nav: (documents: React.ReactNode) => React.ReactNode; send: Send; replied: (s: Submission) => void; events: RecordEvent[] }) {
  const p = s.prepared;
  const user = useUser();
  const narrow = useMedia("(max-width: 1100px)");
  const [side, setSide] = useState<Side>(null);
  const [source, setSource] = useState<Source | null>(p.files[0] ? fileSource(p.files[0]) : null);
  const [open, setOpen] = useState("");
  const [draft, setDraft] = useDraft<Draft>(`decision:${s.id}:${user.id}`, EMPTY_DRAFT);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const covered = !!side && narrow;

  const close = () => { setSide(null); setTimeout(() => opener.current?.focus({ preventScroll: true })); };
  const reveal = (x: Side) => {
    if (!side) opener.current = document.activeElement as HTMLElement;
    setSide(x);
    // Someone stepping through sources keeps their place in the list. Anything else moves into the panel.
    if (narrow || x !== "document") setTimeout(() => heading.current?.focus({ preventScroll: true }));
  };
  useEffect(() => {
    if (!side) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !(e.target as HTMLElement).closest("input:not([type=checkbox]), textarea, select")) close(); };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, [side]);
  useEffect(() => { setProblem(""); }, [user.id]);

  const show = (x: Source) => { setSource(x); reveal("document"); };
  const same = (x: Source) => side === "document" && !!source && JSON.stringify(x) === JSON.stringify(source);
  // A plain function, not a component: a component made here would be rebuilt on every render and drop keyboard focus.
  const links = (list: Source[]) => <span className="sources">{places(list).map((x, i) => <button key={i} className="link" aria-pressed={same(x)} onClick={() => show(x)}>{x.label}</button>)}</span>;
  // Wide screens show the first source beside the row that was opened. On a phone it would cover the row.
  const toggle = (key: string, first?: Source) => { const on = open === key; setOpen(on ? "" : key); if (!on && !narrow && first) show(first); };

  const v = verdict(s, p, user);
  const deciding = isUnderwriter(user) && s.owner === user.name && (s.status === "ready" || s.status === "referred") && !running(s.run);
  const reached = deciding && p.recommendation.action === "refer" && !quoteBlock(s.tiv, p.authority, user);  // "Refer it" no longer helps the person it was sent to
  const accepts = deciding && !quoteBlock(s.tiv, p.authority, user);
  const left = p.items.filter((i) => i.status !== "acknowledged").length;
  const tally = (["met", "refer", "not met", "decline"] as const).map((r) => [p.rules.filter((x) => x.result === r).length, r] as const).filter(([n]) => n).map(([n, r]) => `${n} ${r}`).join(" · ");
  // The total is already the headline of the page, so the target premium takes its place.
  const strip = [...p.facts.filter((f) => f.headline && f.id !== "schedule_total"), ...p.facts.filter((f) => f.id === "target_premium" && !f.headline)];
  const told = (id: string) => p.facts.find((f) => f.id === id && f.state !== "missing")?.value;
  const cover = told("cover_requested"), expiring = told("expiring_terms"), target = Number(told("target_premium")?.replace(/[$,]/g, ""));
  const rate = s.tiv && target ? `$${((target / s.tiv) * 100).toFixed(2)}` : "";
  const act = async (at: string) => { setBusy(true); setProblem(""); const wrong = await send(at); setProblem(wrong); setBusy(false); return !wrong; };
  const go = async (t: Todo) => {
    if (t === "email" || t === "log" || t === "reply") return reveal(t);
    if (t === "again") { await act("/runs"); return; }
    if (t === "ready") { if (await act("/ready")) setSide(null); return; }
    if (t === "refer" && draft.action !== "refer") setDraft({ ...draft, action: "refer", reason: "Over my authority", to: referTo(s!.tiv, s!.prepared!.authority, user)?.name ?? "" });
    setTimeout(() => { document.getElementById("decision")?.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); (document.getElementById("why") ?? document.querySelector<HTMLElement>("#decision input:enabled"))?.focus({ preventScroll: true }); }, 30);
  };
  const title = side === "email" ? `Email to ${p.broker_contact || p.broker}` : side === "log" ? "How this was prepared" : side === "reply" ? `Reply from ${p.broker_contact || p.broker}` : "Documents";
  const mayReply = user.role === "Underwriting assistant" && !s.decisions.length && s.status !== "failed" && !running(s.run);
  return (
    <div className={side ? "work open" : "work"}>
      <Toast text={problem} close={() => setProblem("")} />
      <div className="page file" inert={covered}>
        {nav(source && <button className="link" aria-expanded={side === "document"} onClick={() => (side === "document" ? close() : reveal("document"))}>Documents</button>)}

        <header className="title">
          <div><p className="muted">{p.insured}</p>
            <h1>{s.tiv ? `${money(s.tiv)} insured value` : "Insured value not given"} {v.badge && <span className={`badge ${v.calm ? "calm" : "warn"}`}>{v.badge}</span>}</h1>
            {!v.calm && <p className="title-note">{p.finding}</p>}
            {v.note && <p className={v.calm ? "title-note" : "title-note muted"}>{v.note}</p>}</div>
          <div className="act">
            {v.other && <button className="button" disabled={busy} onClick={() => go(v.other![1])}>{v.other[0]}</button>}
            {v.main && (v.main[1] === "record" ? <Link className="button primary" href={`/submissions/${s.id}/record`}>{v.main[0]}</Link> : <button className={side === v.main[1] ? "button" : "button primary"} disabled={busy} onClick={() => go(v.main![1])}>{v.main[0]}</button>)}
          </div>
        </header>
        {strip.length > 0 && <dl className="strip" style={{ "--n": strip.length } as React.CSSProperties}>{strip.map((f) => {
          const text = f.state === "corrected" ? f.value : (f.headline ?? f.value);
          return <div key={f.id}><dt>{f.label}</dt><dd>{f.sources[0] ? <button className="fig" onClick={() => show(f.sources[0])}>{text}</button> : <b>{text}</b>}</dd></div>;
        })}</dl>}

        <div className="two">
          <div>
            {s.reply && !running(s.run) && <section className="changed"><h2 className="split">What the broker’s reply changed<small>{when(s.reply.at)}</small></h2><Changes list={s.reply.changes} now={p.recommendation.summary} links={links} /></section>}
            <section><h2 className="split">Found by the AI agent{p.findings.length > 0 && <small>{p.findings.every((f) => f.quotes_checked) ? "The sources are confirmed. What they mean is for you to judge." : "Some sources aren’t confirmed. Check them before you rely on this."}</small>}</h2>
              {p.findings.length ? <ul className="items">{p.findings.map((f) => {
                const on = open === "f:" + f.id, extra = f.rules.filter((r) => !f.sources.some((x) => x.file === r)).map(guide);
                return <li key={f.id}>
                  <div className="item"><button aria-expanded={on} onClick={() => toggle("f:" + f.id, places(f.sources)[0])}><em>{LINK[f.link][0]}</em><span>{f.headline}</span></button>{!f.quotes_checked && <span className="meta">Source not confirmed</span>}</div>
                  {on && <div className="item-more"><p>{f.detail}</p><p className="muted">{LINK[f.link][1]}{!f.quotes_checked && " We couldn’t confirm the source, so check it yourself."}</p>
                    {f.ask && <p><b>Ask the broker:</b> {f.ask}</p>}{links([...f.sources, ...extra])}</div>}
                </li>;
              })}</ul> : <p className="empty small">Nothing beyond the open items.</p>}</section>

            <section><h2>{s.status === "decided" ? "Open items when decided" : p.items.length && !left ? "Open items, all accepted" : "Open items"}</h2>
              {p.items.length ? <ul className="items">{p.items.map((i) => {
                const on = open === "i:" + i.id;
                return <li key={i.id}>
                  <div className="item"><button aria-expanded={on} onClick={() => toggle("i:" + i.id, places(i.sources)[0])}><em className={i.kind}>{TAG[i.kind]}</em><span>{i.title}</span></button>
                    {i.status === "acknowledged" ? <span className="meta">Accepted</span> : accepts ? <button className="link" disabled={busy} aria-label={`Accept as open: ${i.title}`} onClick={() => act(`/items/${encodeURIComponent(i.id)}/acknowledge`)}>Accept</button> : <span className="meta">{i.status === "asked" ? "Asked" : i.sources[0]?.label.split(",")[0]}</span>}</div>
                  {on && <div className="item-more"><p>{i.detail}</p>{i.ask && <p><b>Ask the broker:</b> {i.ask}</p>}{links(i.sources)}</div>}
                </li>;
              })}</ul> : <p className="empty small">No open items.</p>}</section>

            {deciding && <section id="decision"><h2>Your decision</h2><DecisionForm key={user.id} s={s} send={send} draft={draft} setDraft={setDraft} /></section>}

            {p.bars.length > 1 && <section><h2>{p.bars[0].label} against {p.bars[1].label.toLowerCase()}</h2><ValueGap bars={p.bars} /></section>}

            <section className="more">
              {p.rules.length > 0 && <details><summary>Appetite guide<span>{tally}</span></summary>
                <ul className="rules">{p.rules.map((r) => <li key={r.id}><div><b>{r.title}</b><p className="meta">{r.because} · <button className="link" onClick={() => show(guide(r.id))}>{r.id}</button></p></div><span>{RESULT[r.result]}</span>{links(r.sources.filter((x) => x.file !== r.id))}</li>)}</ul></details>}
              <details><summary>All facts<span>{p.facts.filter((f) => f.state !== "missing").length} read from the documents</span></summary>
                <dl className="facts">{p.facts.map((f) => <FactRow key={f.id} id={s.id} f={f} can={user.role !== "Compliance" && s.status !== "decided" && s.status !== "failed" && !running(s.run)} send={send} src={links(f.sources)} />)}</dl></details>
            </section>
          </div>

          <div className="rail">
            <section><h2>{reached ? "Why it came to you" : "Recommendation"}</h2>{!reached && <p><b>{p.recommendation.summary}</b></p>}
              <ul className="why">{p.recommendation.because.map((b, i) => <li key={i}>{b.sources[0] ? <button className="fig" title={`${b.text} ${b.rule ?? ""}`} onClick={() => show(b.sources[0])}>{b.short[0]?.toUpperCase() + b.short.slice(1)}</button> : <span title={b.text}>{b.short}</span>}</li>)}</ul>
              <button className="link" onClick={() => reveal("log")}>How this was prepared</button>
              {mayReply && s.status !== "broker" && <p><button className="link" onClick={() => reveal("reply")}>Add a reply from the broker</button></p>}
              {s.status === "broker" && <p><button className="link" onClick={() => reveal("email")}>See the email to the broker</button></p>}</section>
            {events.length > 0 && <section><h2>Activity</h2><ol className="activity">{activity(events).map(({ e, n }) => { const auto = e.kind === "Prepared" || e.seq === 1; return <li key={e.seq}><p>{e.kind === "Prepared" ? "File prepared" : e.kind === "Received" && e.seq === 1 ? `Received from ${s.broker}` : n > 1 ? `Accepted ${n} open items` : e.text}</p><p className="meta">{auto ? "" : `${e.actor}, `}{when(e.at)}</p></li>; })}</ol></section>}
            <section><h2>Details</h2><dl className="details"><dt>Broker</dt><dd>{p.broker}</dd><dt>Business</dt><dd>{p.business}</dd>{cover && <><dt>Cover</dt><dd>{cover}</dd></>}{rate && <><dt>Target rate</dt><dd>{rate} per $100</dd></>}{expiring && <><dt>Expiring</dt><dd>{expiring}</dd></>}<dt>Effective</dt><dd>{p.effective}</dd>{s.status !== "decided" && <><dt>Can quote</dt><dd>{p.authority ?? "Nobody"}</dd></>}<dt>With</dt><dd>{s.owner}</dd><dt>File</dt><dd>{s.id}</dd></dl></section>
          </div>
        </div>
      </div>

      <aside className="side" hidden={!side} aria-labelledby="side-title" role={covered ? "dialog" : undefined} aria-modal={covered || undefined}>
        <div className="side-head"><h2 id="side-title" ref={heading} tabIndex={-1}>{title}</h2><button className="close" aria-label="Close panel" onClick={close}><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.6" /></svg></button></div>
        <div className="side-body">
          {side === "document" && source && <Documents id={s.id} files={p.files} source={source} onPick={setSource} />}
          {side === "email" && <Email key={user.id} s={s} send={send} />}
          {side === "reply" && <BrokerReply key={user.id} s={s} done={(x) => { replied(x); setSide("log"); }} />}
          {side === "log" && <RunLog s={s} send={send} />}
        </div>
      </aside>
    </div>
  );
}

/** The recommendation comes first, because it is what the reply was for. */
function Changes({ list, now, links }: { list: Change[]; now: string; links: (x: Source[]) => React.ReactNode }) {
  const advice = list.find((c) => c.kind === "recommendation"), rest = list.filter((c) => c !== advice);
  return <>
    {advice ? <div className="turn"><p><s>{advice.was}</s><b>{advice.now}</b></p>{advice.why && <p className="muted">{advice.why}</p>}</div>
      : <div className="turn"><p>{list.length ? "The recommendation is the same: " : "Nothing changed. The recommendation is still: "}<b>{now}</b></p></div>}
    {rest.length > 0 && <dl>{rest.map((c, i) => <div key={i}><dt>{c.label}</dt><dd>{c.kind === "settled" ? c.was : <>{c.was && <s>{c.was}</s>}<b>{c.now}</b></>}</dd>{links(c.sources)}</div>)}</dl>}
  </>;
}

function FactRow({ id, f, can, send, src }: { id: string; f: Fact; can: boolean; send: Send; src: React.ReactNode }) {
  const user = useUser();
  const [value, setValue] = useDraft<string | null>(`fact:${id}:${f.id}:${user.id}`, null);
  const [problem, setProblem] = useState("");
  const stop = () => { setValue(null); setProblem(""); };
  const before = f.state === "missing" ? "" : f.value;
  return (
    <div><dt>{f.label}</dt>
      <dd>{value === null || !can ? <><span className={f.state === "missing" ? "muted" : undefined}>{f.value}</span>{f.state === "conflict" && <i className="dot" role="img" aria-label="Documents disagree" title="Documents disagree" />}
        {can && <button className="link edit" aria-label={`Correct ${f.label}`} onClick={() => setValue(before)}>Correct</button>}
        {f.state === "unverified" && <p className="meta">Not confirmed. {f.problem}</p>}
        {f.was !== null && <p className="meta">Was {f.was}. Corrected by {f.by}</p>}
      </> : <form onSubmit={async (e) => { e.preventDefault(); setProblem(""); const wrong = await send(`/facts/${encodeURIComponent(f.id)}`, { value }, "PATCH"); if (wrong) setProblem(wrong); else stop(); }}>
        <input aria-label={f.label} autoFocus value={value} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === "Escape" && value === before && stop()} /><button className="link" disabled={!value.trim() || value === before}>Save</button><button type="button" className="link" onClick={stop}>Cancel</button>
        {problem && <p className="error" role="alert">{problem}</p>}
      </form>}</dd>{src}</div>
  );
}
