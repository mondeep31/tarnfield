"use client";
import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { api } from "@/lib/api";
import { groups, nameOf, type Tab } from "@/lib/queue";
import { age } from "@/lib/time";
import type { Row } from "@/lib/types";
import { money } from "@/lib/users";

const EMPTY: Record<Tab, string> = { mine: "Nothing needs you right now.", others: "Nothing here right now.", broker: "No questions are out with a broker.", decided: "No decisions yet." };

/** "Outside the guide: pass on now" has its reason in bold, so it stands out from the ordinary steps. */
const Next = ({ text }: { text: string }) => { const at = text.indexOf(": "); return /^(Outside|Complete)/.test(text) ? <><b>{text.slice(0, at)}</b>{text.slice(at)}</> : text; };

export default function Queue() {
  const user = useUser();
  // Checked every minute so waiting times stay true, and sooner while a file is waiting for the agents.
  const { data, error, mutate } = useSWR("/submissions", () => api<Row[]>("/submissions", user.id), { refreshInterval: (d) => (d?.some((r) => r.status === "preparing") ? 15_000 : 60_000), shouldRetryOnError: false });
  const [picked, setPicked] = useState<Tab | null>(null);
  if (!data) return error ? <div className="page"><h1>Submissions didn’t load</h1><p className="after">{error.message} <button className="link" onClick={() => mutate()}>Try again</button></p></div>
    : <div className="page"><h1>Submissions</h1><p className="meta after" role="status">Loading…</p></div>;
  const by = groups(data, user);
  const reader = user.role === "Compliance";
  const tabs: [Tab, string][] = [...(reader ? [] : [["mine", "Needs you"] as [Tab, string]]), ["others", reader ? "In progress" : "With others"], ["broker", "Waiting on broker"], ["decided", "Decided"]];
  const tab = picked && tabs.some(([t]) => t === picked) ? picked : tabs[0][0];
  const rows = by[tab], people = tab !== "mine";
  return (
    <div className="page">
      <header className="split"><h1>Submissions</h1>{user.role === "Underwriting assistant" && <Link className="button" href="/new">New submission</Link>}</header>
      <div className="tabs" role="group" aria-label="Show">{tabs.map(([t, l]) => <button key={t} aria-pressed={t === tab} onClick={() => setPicked(t)}>{l}<b>{by[t].length}</b></button>)}</div>
      {rows.length ? <table className="queue">
        <thead><tr><th className="num">Insured value</th><th>Insured</th><th>Next step</th>{people && <th>With</th>}<th>Broker</th><th className="num">{tab === "decided" ? "Received" : "Waiting"}</th></tr></thead>
        <tbody>{rows.map((r) => { const unread = r.status === "preparing" || r.status === "failed"; return <tr key={r.id}>
          <td className="num">{r.tiv ? <b>{money(r.tiv)}</b> : <span className="muted">{unread ? "Not read" : "Not given"}</span>}</td><td><Link href={`/submissions/${r.id}`}>{nameOf(r)}</Link></td>
          <td className={r.status === "failed" ? "error" : r.status === "preparing" ? "muted" : undefined}><Next text={r.next} /></td>{people && <td className="muted">{r.status === "preparing" ? "AI agent" : r.owner}</td>}<td className="muted">{r.broker}</td>
          <td className={r.late && tab !== "decided" ? "num late" : "num muted"}>{age(r.received)}{tab === "decided" ? " ago" : r.late && ", late"}</td></tr>; })}</tbody>
      </table> : <p className="empty">{EMPTY[tab]}</p>}
    </div>
  );
}
