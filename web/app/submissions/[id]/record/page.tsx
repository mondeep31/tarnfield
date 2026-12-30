"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { api } from "@/lib/api";
import type { RecordEvent, Submission } from "@/lib/types";

export default function RecordPage() {
  const { id } = useParams<{ id: string }>();
  const user = useUser();
  const { data: s, error } = useSWR(`/submissions/${id}`, () => api<Submission>(`/submissions/${id}`, user.id), { shouldRetryOnError: false });
  const { data: events } = useSWR(`/submissions/${id}/record`, () => api<RecordEvent[]>(`/submissions/${id}/record`, user.id), { shouldRetryOnError: false });
  if (error) return <div className="page"><h1>This record can’t be opened</h1><p>{error.message}</p><p><Link href="/">Back to submissions</Link></p></div>;
  if (!s || !events) return <div className="page"><p className="meta">Loading…</p></div>;
  const d = s.decisions.at(-1);
  const days = [...new Set(events.map((e) => e.at.split(", ")[0]))];
  return (
    <div className="page record">
      <nav className="top" aria-label="File"><Link href={`/submissions/${id}`}>Back to the file</Link></nav>
      <header><h2>{s.insured}</h2><p className="meta">{s.id} · Entries can be added, never changed</p></header>
      <section className="verdict"><h1>{!d ? "No decision yet." : d.action === "refer" ? `${d.by} referred this to ${d.to}.` : d.action === "quote" ? `${d.by} decided to quote.` : `${d.by} declined this.`}</h1>
        {d && <><p>{d.note}</p><p className="meta">{d.reason}. {d.agreed === null ? "Decided after a referral, as the agents recommended." : `${d.agreed ? "Same as" : "Different from"} the agents’ recommendation.`}</p></>}
        <div className="act"><button className="button" onClick={() => window.print()}>Print or save as PDF</button></div></section>
      {days.map((day) => <section key={day}><h2>{day}</h2><ol className="events">{events.filter((e) => e.at.startsWith(day)).map((e) => (
        <li key={e.seq}><time className="meta">{e.at.split(", ")[1].slice(0, 5)}</time>
          <div><b>{e.text}</b><p className="meta">{e.actor}</p>{e.detail.length > 0 && <dl>{e.detail.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}</div>
          <span className="meta mono" title={`Computed from this entry and the one before it: ${e.hash}`}>{e.hash.slice(0, 8)}</span></li>
      ))}</ol></section>)}
    </div>
  );
}
