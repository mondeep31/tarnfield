"use client";
import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { api } from "@/lib/api";
import type { Row } from "@/lib/types";
import { money } from "@/lib/users";

type Tab = "mine" | "others" | "broker" | "decided";

export default function Queue() {
  const user = useUser();
  const { data, error, mutate } = useSWR("/submissions", () => api<Row[]>("/submissions", user.id));
  const [picked, setPicked] = useState<Tab | null>(null);
  if (error) return <div className="page"><h1>Submissions didn’t load</h1><p>{error.message} <button className="link" onClick={() => mutate()}>Try again</button></p></div>;
  if (!data) return <div className="page"><h1>Submissions</h1><p className="meta">Loading…</p></div>;
  const active = data.filter((r) => r.status !== "decided" && r.status !== "broker");
  const groups: Record<Tab, Row[]> = {
    mine: active.filter((r) => r.owner === user.name), others: active.filter((r) => r.owner !== user.name),
    broker: data.filter((r) => r.status === "broker"), decided: data.filter((r) => r.status === "decided"),
  };
  const reader = user.role === "Compliance";
  const tabs: [Tab, string][] = [...(reader ? [] : [["mine", "Needs you"] as [Tab, string]]), ["others", reader ? "In progress" : "With others"], ["broker", "Waiting on broker"], ["decided", "Decided"]];
  const tab = picked && tabs.some(([t]) => t === picked) ? picked : tabs[0][0];
  const rows = groups[tab];
  return (
    <div className="page">
      <h1>Submissions</h1>
      <div className="tabs" role="group" aria-label="Show">{tabs.map(([t, l]) => <button key={t} aria-pressed={t === tab} onClick={() => setPicked(t)}>{l}<b>{groups[t].length}</b></button>)}</div>
      {rows.length ? <div className="scroll"><table className="queue">
        <thead><tr><th className="num">Insured value</th><th>Insured</th><th>Next step</th>{tab !== "mine" && <th>With</th>}<th>Broker</th><th className="num">Waiting</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}>
          <td className="num"><b>{r.tiv ? money(r.tiv) : "Not read"}</b></td><td><Link href={`/submissions/${r.id}`}>{r.insured}</Link></td><td>{r.next}</td>{tab !== "mine" && <td className="muted">{r.owner}</td>}<td className="muted">{r.broker}</td><td className={r.late ? "num late" : "num muted"}>{r.age}</td></tr>)}</tbody>
      </table></div> : <p className="empty">{tab === "mine" ? "Nothing needs you right now." : tab === "decided" ? "No decisions yet." : "Nothing here right now."}</p>}
    </div>
  );
}
