"use client";
import Link from "next/link";
import { useState } from "react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { api, fetchRecord } from "@/lib/api";
import { verify } from "@/lib/chain";
import { nameOf } from "@/lib/queue";
import { clockUtc as clock, dayUtc as day } from "@/lib/time";
import type { RecordEvent, Submission } from "@/lib/types";

const Lines = ({ lines }: { lines: [string, string][] }) => <dl>{lines.map(([k, v], i) => <div key={i}><dt>{lines[i - 1]?.[0] === k ? <span className="sr">{k}</span> : k}</dt><dd>{v}</dd></div>)}</dl>;
/** A prepared file has dozens of lines. The reasons stay in view and the rest opens. Printing opens everything. */
function Detail({ lines }: { lines: [string, string][] }) {
  if (lines.length <= 14) return lines.length ? <Lines lines={lines} /> : null;
  const first = lines.filter(([k]) => k === "Reason"), rest = lines.filter(([k]) => k !== "Reason");
  return <><Lines lines={first} /><details><summary>All information used<span>{rest.length} entries</span></summary><Lines lines={rest} /></details></>;
}

export default function RecordPage() {
  const { id } = useParams<{ id: string }>();
  const user = useUser(), path = `/submissions/${encodeURIComponent(id)}`;
  const { data: s, error, mutate } = useSWR(path, () => api<Submission>(path, user.id), { shouldRetryOnError: false });
  const { data: record, error: lost, mutate: again } = useSWR(`${path}/record`, () => fetchRecord(path, user.id), { shouldRetryOnError: false });
  const [checked, setChecked] = useState<{ of: RecordEvent[]; right: boolean[]; altered: RecordEvent | null } | null>(null);
  const events = record?.events;
  if (!s || !events) { const e = (!s && error) || (!events && lost); return e
    ? <div className="page"><h1>This record didn’t load</h1><p className="after">{e.message}</p><p className="after"><button className="link" onClick={() => { mutate(); again(); }}>Try again</button> or <Link href="/">go back to submissions</Link></p></div>
    : <div className="page"><p className="meta" role="status">Loading…</p></div>; }
  const d = s.decisions.at(-1);
  const check = async (list: RecordEvent[], altered: RecordEvent | null = null) => setChecked({ of: events, right: await verify(list), altered });
  // Altered in this browser's copy only. The entry's fingerprint is left as it was, as it would be if someone edited the database.
  const alter = () => { const last = events.at(-1)!, altered = { ...last, text: `${last.text} (altered)` }; check([...events.slice(0, -1), altered], altered); };
  const result = checked?.of === events ? checked : null, wrong = result?.right.filter((x) => !x).length ?? 0;
  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify({ submission: s.id, how: "hash = SHA-256 of prev followed by the compact JSON of seq, at, actor, kind, text, detail, in that order. The first prev is 64 zeros.", events }, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = `${s.id} record.json`; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const days = [...new Set(events.map((e) => day(e.at)))];
  return (
    <div className="page record">
      <nav className="top" aria-label="File"><Link href={`/submissions/${id}`}>Back to the file</Link></nav>
      <header><h2>{nameOf(s)}</h2><p className="meta">{s.id}{record.intact && " · Record checked: no entry has been changed"}</p>{record.intact === false && <p className="error" role="alert">This record does not add up. An entry was changed after it was written.</p>}</header>
      <section className="verdict"><h1>{!d ? "No decision yet." : d.action === "refer" ? `${d.by} referred this to ${d.to}.` : d.action === "quote" ? `${d.by} decided to quote.` : `${d.by} declined this.`}</h1>
        {d && <><p>{d.note}</p><p className="meta">{d.reason}. {d.agreed === null ? "Decided after a referral." : `${d.agreed ? "Same as" : "Different from"} the agents’ recommendation.`}</p></>}
        <div className="act"><button className="button" onClick={() => { document.querySelectorAll("details").forEach((x) => { x.open = true; }); window.print(); }}>Print or save as PDF</button><button className="button" onClick={download}>Download</button><button className="button" onClick={() => check(events)}>Check it yourself</button></div>
        {result && <div className="checking" role="status">
          <p className={wrong && !result.altered ? "error" : undefined}><b>{result.altered ? "The altered entry was caught." : wrong ? `${wrong} of ${events.length} entries don’t match.` : `All ${events.length} entries match.`}</b> {result.altered ? "One entry was altered in this browser’s copy, so it no longer gives its fingerprint. The real record has not changed." : "Your browser worked out every fingerprint again, without asking the server."}</p>
          <p className="meta">{result.altered ? <button className="link" onClick={() => check(events)}>Put it back</button> : <>This can’t show whether entries were cut off the end. The server’s log is used for that. {!wrong && <button className="link" onClick={alter}>Try altering an entry</button>}</>}</p>
        </div>}</section>
      {days.map((x) => <section key={x}><h2>{x} <small className="meta">UTC</small></h2><ol className="events">{events.filter((e) => day(e.at) === x).map((e) => (
        <li key={e.seq} className={result?.altered?.seq === e.seq ? "altered" : undefined}><time className="meta" dateTime={e.at}>{clock(e.at)}</time>
          <div><b>{result?.altered?.seq === e.seq ? result.altered.text : e.text}</b><p className="meta">{e.actor}</p><Detail lines={e.detail} /></div>
          <span className="meta mono" title={`Computed from this entry and the one before it: ${e.hash}`}>{result && <span className={result.right[e.seq - 1] ? "ok" : "bad"}>{result.right[e.seq - 1] ? "Matches " : "Doesn’t match "}</span>}{e.hash.slice(0, 8)}</span></li>
      ))}</ol></section>)}
    </div>
  );
}
