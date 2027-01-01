"use client";
import Link from "next/link";
import { useState } from "react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { api, fetchRecord } from "@/lib/api";
import { verify } from "@/lib/chain";
import { nameOf } from "@/lib/queue";
import { clock, day } from "@/lib/time";
import type { RecordEvent, Submission } from "@/lib/types";

const Lines = ({ lines }: { lines: [string, string][] }) => <dl>{lines.map(([k, v], i) => <div key={i}><dt>{lines[i - 1]?.[0] === k ? <span className="sr">{k}</span> : k}</dt><dd>{v}</dd></div>)}</dl>;
/** Codes for auditors stay in the stored record. On the page they would only be noise. */
const readable = (lines: [string, string][]) => lines.filter(([k]) => !k.startsWith("SHA-256")).map(([k, v]): [string, string] => [k, v.replace(/ SHA-256 of the original: \w+$/, "")]);
/** A prepared file has dozens of lines. The reasons stay in view and the rest opens. Printing opens everything. */
function Detail({ lines: all }: { lines: [string, string][] }) {
  const lines = readable(all);
  if (lines.length <= 14) return lines.length ? <Lines lines={lines} /> : null;
  const first = lines.filter(([k]) => k === "Reason"), rest = lines.filter(([k]) => k !== "Reason");
  return <><Lines lines={first} /><details><summary>Everything this was based on<span>{rest.length} details</span></summary><Lines lines={rest} /></details></>;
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
  // Altered in this browser's copy only. The entry's stored sum is left as it was, as it would be if someone edited the database.
  const alter = () => { const last = events.at(-1)!, altered = { ...last, text: `${last.text} (example change)` }; check([...events.slice(0, -1), altered], altered); };
  const result = checked?.of === events ? checked : null, wrong = result?.right.filter((x) => !x).length ?? 0;
  const days = [...new Set(events.map((e) => day(e.at)))];
  return (
    <div className="page record">
      <nav className="top" aria-label="File"><Link href={`/submissions/${id}`}>Back to the file</Link></nav>
      <header><h2>{nameOf(s)}</h2><p className="meta">{s.id}{record.intact && " · Nothing here has been changed since it was written"}</p>{record.intact === false && <p className="error" role="alert">Something in this record was changed after it was written. Don’t rely on it until someone has looked into it.</p>}</header>
      <section className="verdict"><h1>{!d ? "No decision yet." : d.action === "refer" ? `${d.by} referred this to ${d.to}.` : d.action === "quote" ? `${d.by} decided to quote.` : `${d.by} declined this.`}</h1>
        {d && <><p>{d.note}</p><p className="meta">{d.reason}. {d.agreed === null ? "The advice was to send it to someone senior, and it was." : `${d.agreed ? "Same as" : "Different from"} the agents’ recommendation.`}</p></>}
        <div className="act"><button className="button" onClick={() => { document.querySelectorAll("details").forEach((x) => { x.open = true; }); window.print(); }}>Print or save as PDF</button><button className="button" onClick={() => check(events)}>Check for changes</button></div>
        {result && <div className="checking" role="status">
          <p className={wrong && !result.altered ? "error" : undefined}><b>{result.altered ? "The change was found." : wrong ? `${wrong} of ${events.length} entries may have been changed.` : `All ${events.length} entries are as they were written.`}</b> {result.altered ? "This is only an example on your screen. The entry marked in red was changed, and the check caught it. The real record is untouched." : wrong ? "They are marked in red below. Don’t rely on this record until someone has looked into it." : ""}</p>
          <p className="meta">{result.altered ? <button className="link" onClick={() => check(events)}>End the example</button> : <>This check can’t tell if the latest entries were removed. {!wrong && <button className="link" onClick={alter}>See an example of a change</button>}</>}</p>
        </div>}</section>
      {days.map((x) => <section key={x}><h2>{x}</h2><ol className="events">{events.filter((e) => day(e.at) === x).map((e) => (
        <li key={e.seq} className={result && !result.right[e.seq - 1] ? "altered" : undefined}><time className="meta" dateTime={e.at}>{clock(e.at)}</time>
          <div><b>{result?.altered?.seq === e.seq ? result.altered.text : e.text}</b><p className="meta">{e.actor}</p><Detail lines={e.detail} /></div>
          {result && <span className={`meta ${result.right[e.seq - 1] ? "ok" : "bad"}`}>{result.right[e.seq - 1] ? "Unchanged" : "Changed"}</span>}</li>
      ))}</ol></section>)}
    </div>
  );
}
