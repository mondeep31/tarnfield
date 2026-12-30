"use client";
import { useEffect, useRef } from "react";
import type { DocId, Source } from "@/lib/types";
import { FIRST_FIVE, INCURRED, LOCATIONS, LOSSES, PREMIUM, SOV_TOTAL, total } from "@/lib/mock/documents";

const DOCS: { id: DocId; name: string; file: string }[] = [
  { id: "sov", name: "Schedule", file: "Calloway SOV 2027 FINAL v3.xlsx" }, { id: "app", name: "Application", file: "Calloway application signed.pdf" },
  { id: "loss", name: "Loss runs", file: "Halvorsen loss runs 2022-2026.pdf" }, { id: "note", name: "Covering note", file: "Email from Dev Lattimer" },
];
const n = (v: number) => v.toLocaleString("en-US");

export function Documents({ source, onPick }: { source: Source; onPick: (s: Source) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const key = source.doc + source.marks.join();
  useEffect(() => { box.current?.querySelector("mark, .hit")?.scrollIntoView({ block: "nearest", inline: "center" }); }, [key]);
  const on = (id: string) => source.marks.includes(id);
  const M = ({ id, children }: { id: string; children: React.ReactNode }) => (on(id) ? <mark>{children}</mark> : <>{children}</>);
  const doc = DOCS.find((d) => d.id === source.doc)!;
  return (
    <div className="docs">
      <div className="doc-tabs" role="group" aria-label="Documents">
        {DOCS.map((d) => <button key={d.id} aria-pressed={d.id === source.doc} onClick={() => onPick({ doc: d.id, ref: d.name, marks: [] })}>{d.name}</button>)}
      </div>
      <div className="doc-body" ref={box} tabIndex={0} aria-label={doc.file}>
        {source.doc === "sov" && <Sheet on={on} />}
        {source.doc === "app" && (
          <div className="paper">
            <div className="paper-head"><b>Commercial insurance application</b><span>Page 2 of 4</span></div>
            <dl className="form">
              <div className="wide"><dt>Named insured</dt><dd><M id="name">Calloway Cold Storage, Inc.</M></dd></div>
              <div><dt>FEIN</dt><dd><M id="fein">00-4418207</M></dd></div>
              <div><dt>Proposed effective date</dt><dd><M id="eff">02/01/2027</M></dd></div>
              <div className="wide"><dt>Description of operations</dt><dd><M id="ops">Refrigerated and dry warehousing for food distributors. Cross-docking at two sites.</M></dd></div>
              <div><dt>Number of locations</dt><dd><M id="locs">5</M></dd></div>
              <div><dt>Total insured value, all locations</dt><dd><M id="tiv">$ {n(FIRST_FIVE)}</M></dd></div>
              <div><dt>Expiring carrier</dt><dd>Halvorsen Mutual</dd></div><div><dt>Expiring premium</dt><dd>$ 242,000</dd></div>
              <div className="wide"><dt>Process safety management plan attached?</dt><dd><M id="psm">(blank)</M></dd></div>
            </dl>
          </div>
        )}
        {source.doc === "loss" && (
          <div className="paper">
            <div className="paper-head"><b>Halvorsen Mutual<br />Loss experience report</b><span>Page 1 of 1</span></div>
            <p>Insured: Calloway Cold Storage, Inc.<br /><M id="valued">Losses valued as of 14 September 2026</M></p>
            <table className="losses"><thead><tr><th>Date</th><th>Description</th><th>Paid</th><th>Reserved</th><th>Status</th></tr></thead>
              <tbody>{LOSSES.map((l, i) => <tr key={i} className={on("l" + i) ? "hit" : undefined}><td>{l.date || l.year}</td><td>{l.what}</td><td>{n(l.paid)}</td><td>{n(l.reserved)}</td><td>{l.status}</td></tr>)}</tbody>
              <tfoot><tr className={on("total") ? "hit" : undefined}><td colSpan={2}>Total incurred {n(INCURRED)}</td><td colSpan={3}>Premium {n(PREMIUM)}</td></tr></tfoot></table>
          </div>
        )}
        {source.doc === "note" && (
          <div className="paper letter">
            <p className="paper-meta">From: Dev Lattimer, Lattimer &amp; Rowe<br />Sent: 30 December 2026, 09:11<br />Subject: New business, Calloway Cold Storage, 2/1</p>
            <p>Morning,</p>
            <p>Please find attached a new submission for Calloway. Family-owned, third generation, very well run. They have been with Halvorsen for years and are moving over service, not price.</p>
            <p><M id="noopen">Clean account, no open claims.</M> <M id="target">Looking to land around $265,000.</M></p>
            <p>This one is out with a couple of other markets, so a quick read would help.</p><p>Dev</p>
          </div>
        )}
      </div>
    </div>
  );
}

function Sheet({ on }: { on: (id: string) => boolean }) {
  const cols = "ABCDEFGHIJK".split("");
  const cells = (l: (typeof LOCATIONS)[number]) => [...l.map((v) => (typeof v === "number" ? n(v) : v)), n(total(l))];
  const line = (r: number, vals: string[], cls = "") => (
    <tr key={r} className={cls}><th scope="row">{r}</th>{vals.map((v, i) => <td key={i} className={(on(cols[i] + r) ? "hit " : "") + (i > 6 ? "r" : "")}>{v}</td>)}</tr>
  );
  const pad = (first: string, last: string) => [first, ...Array(9).fill(""), last];
  return (
    <table className="sheet">
      <thead><tr><th aria-label="Row" />{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>
        <tr><th scope="row">1</th><td colSpan={11}><b>CALLOWAY COLD STORAGE: STATEMENT OF VALUES 2027</b></td></tr>
        <tr><th scope="row">2</th><td colSpan={11}>updated by R. Calloway, added new sites</td></tr>
        {line(3, Array(11).fill(""))}
        {line(4, ["Loc", "Address", "Occupancy", "Const", "Yr blt", "Roof", "Spk", "Building", "Contents", "BI", "Total"], "h")}
        {LOCATIONS.slice(0, 5).map((l, i) => line(5 + i, cells(l)))}
        {line(10, pad("", n(FIRST_FIVE)), "h")}
        {LOCATIONS.slice(5).map((l, i) => line(11 + i, cells(l)))}
        {line(13, pad("TOTAL", n(SOV_TOTAL)), "h")}
      </tbody>
    </table>
  );
}
