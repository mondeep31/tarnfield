"use client";
import { useEffect, useRef, useState } from "react";
import useSWRImmutable from "swr/immutable";
import { Pdf } from "./pdf";
import { useUser } from "./shell";
import { api, fetchFile, fileUrl } from "@/lib/api";
import { bringInto, locate } from "@/lib/quote";
import type { File, Reference, SheetFile, Source } from "@/lib/types";

const NAMES = { schedule: "Schedule", application: "Application", loss_runs: "Loss runs", covering_note: "Covering note", other: "Other" };
const tabName = (f: File, all: File[]) => { const same = all.filter((x) => x.kind === f.kind); return NAMES[f.kind] + (same.length > 1 ? ` ${same.indexOf(f) + 1}` : ""); };
export const fileSource = (f: File): Source => ({ kind: "file", file: f.name, label: f.name, page: null, sheet: null, cells: [], quote: "" });
const type = (name: string) => { const x = name.split(".").pop()!.toLowerCase(); return x === "pdf" ? "pdf" : /^(xlsx|xlsm|xls|csv)$/.test(x) ? "sheet" : /^(txt|eml|md)$/.test(x) ? "text" : /^(png|jpe?g|gif|webp)$/.test(x) ? "image" : "other"; };

export function Documents({ id, files, source, onPick }: { id: string; files: File[]; source: Source; onPick: (s: Source) => void }) {
  const isFile = source.kind === "file";
  const kind = isFile ? type(source.file) : "reference";
   const key = JSON.stringify([source.file, source.page, source.quote, source.cells]);
  // Which source was looked for, and whether it was found. Nothing is said until the page has been searched.
  const [seen, setSeen] = useState<{ key: string; found: boolean } | null>(null);
  const found = (ok: boolean) => setSeen({ key, found: ok });
  const lost = source.quote && seen?.key === key && !seen.found;
  return (
    <div className="docs">
      <div className="doc-tabs" role="group" aria-label="Documents">
        {files.map((f) => <button key={f.name} title={f.name} aria-pressed={isFile && f.name === source.file} onClick={() => onPick(fileSource(f))}>{tabName(f, files)}</button>)}
        {!isFile && <button aria-pressed="true">{source.kind === "guide" ? `Guide ${source.file}` : source.file}</button>}
      </div>
      {lost && <p className="doc-quote"><b>{source.page ? `Quoted from page ${source.page}` : "Quoted from this file"}, but it can’t be highlighted:</b> “{source.quote}”</p>}
      <div className="doc-body" tabIndex={0} role="region" aria-label={source.label || source.file}>
        {kind === "reference" ? <RecordView source={source} onLocated={found} />
          : kind === "sheet" ? <SheetView id={id} source={source} onLocated={found} />
          : <Raw key={source.file} id={id} source={source} kind={kind} onLocated={found} />}
      </div>
      {isFile && <Original id={id} name={source.file} />}
    </div>
  );
}

function Original({ id, name }: { id: string; name: string }) {
  return <p className="doc-foot"><span title={name}>{name}</span><a href={"/api" + fileUrl(id, name)} download={name}>Download the original</a></p>;
}

const Problem = ({ error, retry }: { error: Error; retry: () => void }) => <p className="doc-note" role="alert">{error.message} <button className="link" onClick={() => retry()}>Try again</button></p>;
const Opening = () => <p className="doc-note">Opening the file…</p>;

/** Scrolls to the first highlight once it is on the page, and reports whether there was one. */
function useHighlight(ready: boolean, key: string, onLocated: (found: boolean) => void) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!ready) return; const hit = box.current?.querySelector("mark, .hit"); bringInto(hit); onLocated(!!hit); }, [ready, key]);
  return box;
}

function Marked({ text, quote }: { text: string; quote: string }) {
  const out: React.ReactNode[] = []; let from = 0;
  for (const [a, b] of (quote ? locate(text, quote) : []).sort((x, y) => x[0] - y[0])) { if (a < from) continue; out.push(text.slice(from, a), <mark key={a}>{text.slice(a, b)}</mark>); from = b; }
  return <>{out}{text.slice(from)}</>;
}

function Raw({ id, source, kind, onLocated }: { id: string; source: Source; kind: string; onLocated: (f: boolean) => void }) {
  const user = useUser(), path = fileUrl(id, source.file);
  const { data, error, mutate } = useSWRImmutable(["file", path], () => fetchFile(path, user.id), { shouldRetryOnError: false });
  const text = kind === "text" && data ? new TextDecoder().decode(data) : "";
  const box = useHighlight(!!data && kind !== "pdf", source.quote, onLocated);
  if (error) return <Problem error={error} retry={mutate} />;
  if (!data) return <Opening />;
  if (kind === "pdf") return <Pdf data={data} source={source} onLocated={onLocated} />;
  if (kind === "text") return <div ref={box} className="paper letter"><Marked text={text} quote={source.quote} /></div>;
  if (kind === "image") return <div ref={box} className="pdf"><img src={"/api" + path} alt={source.file} /></div>;
  return <div ref={box}><p className="doc-note">This kind of file can’t be shown here. Download the original instead.</p></div>;
}

function RecordView({ source, onLocated }: { source: Source; onLocated: (f: boolean) => void }) {
  const user = useUser(), path = `/references/${encodeURIComponent(source.file)}`;
  const { data, error, mutate } = useSWRImmutable(path, () => api<Reference>(path, user.id), { shouldRetryOnError: false });
  const box = useHighlight(!!data, source.file + source.quote, onLocated);
  if (error) return <Problem error={error} retry={mutate} />;
  if (!data) return <Opening />;
  // A quote may cover several lines, each as "label: value".
  const parts = source.quote.split("\n").map((q) => data.lines.reduce((t, [l]) => (t.toLowerCase().startsWith(l.toLowerCase() + ": ") ? t.slice(l.length + 2) : t), q.trim())).filter(Boolean);
  return (
    <div ref={box} className="paper"><p className="paper-meta">{source.kind === "guide" ? (data.lines[0]?.[0] === "Source" ? data.lines[0][1] : "Appetite guide") : "Tarnfield policy system"}, {data.ref}</p>
      <h3>{data.title}</h3>
      {source.kind === "guide" ? <p><Marked text={data.lines.at(-1)?.[1] ?? ""} quote={source.quote} /></p>
        : <dl className="ref">{data.lines.map(([l, v], i) => <div key={i}><dt>{l}</dt><dd><Marked text={v} quote={parts.find((p) => locate(v, p).length) ?? ""} /></dd></div>)}</dl>}
    </div>
  );
}

const letters = (n: number) => { let s = ""; for (; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s; return s; };
const split = (ref: string): [number, number] => { const m = /^\$?([A-Z]+)\$?(\d+)$/i.exec(ref.trim()); return m ? [[...m[1].toUpperCase()].reduce((n, c) => n * 26 + c.charCodeAt(0) - 64, 0), Number(m[2])] : [0, 0]; };
/** Turns "B11", "B11:K11" and quotes such as "B6=415 Industrial Blvd" into single cells. */
function cellsOf(s: Source) {
  const out = new Set<string>();
  for (const c of s.cells.length ? s.cells : [...s.quote.matchAll(/\b([A-Z]{1,3}\d+)=/g)].map((m) => m[1])) {
    const [a, b = a] = c.replace(/^.*!/, "").split(":"), [c1, r1] = split(a), [c2, r2] = split(b);
    for (let r = r1; r && r <= r2 && r - r1 < 500; r++) for (let k = c1; k <= c2; k++) out.add(letters(k) + r);
  }
  return out;
}

function SheetView({ id, source, onLocated }: { id: string; source: Source; onLocated: (f: boolean) => void }) {
  const user = useUser(), path = `/submissions/${encodeURIComponent(id)}/sheets/${encodeURIComponent(source.file)}`;
  const { data, error, mutate } = useSWRImmutable(path, () => api<SheetFile>(path, user.id), { shouldRetryOnError: false });
  const [picked, setPicked] = useState<{ key: string; name: string } | null>(null);
  const key = JSON.stringify([source.file, source.sheet, source.cells, source.quote]);
  const name = picked?.key === key ? picked.name : source.sheet;
  const sheet = data?.sheets.find((s) => s.name === name) ?? data?.sheets[0];
  const box = useHighlight(!!sheet, key + sheet?.name, onLocated);
  if (error) return <Problem error={error} retry={mutate} />;
  if (!sheet) return data ? <p className="doc-note">This workbook is empty.</p> : <Opening />;
  const hits = cellsOf(source), values = new Map<string, string | number | boolean | null>();
  let cols = 1, last = 1;
  for (const r of sheet.rows) for (const c of r.cells) if (c.value !== null && c.value !== "") { values.set(c.ref, c.value); const [k, n] = split(c.ref); cols = Math.max(cols, k); last = Math.max(last, n); }
  for (const h of hits) { const [k, n] = split(h); cols = Math.max(cols, k); last = Math.max(last, n); }
  const C = Array.from({ length: cols }, (_, i) => letters(i + 1));
  const show = (v: unknown) => (typeof v === "number" ? (Math.abs(v) >= 10_000 ? v.toLocaleString("en-US") : String(v)) : typeof v === "boolean" ? (v ? "TRUE" : "FALSE") : (v as string) ?? "");
  return (
    <div ref={box}>
      {data!.sheets.length > 1 && <div className="sheet-tabs" role="group" aria-label="Sheets">{data!.sheets.map((s) => <button key={s.name} aria-pressed={s === sheet} onClick={() => setPicked({ key, name: s.name })}>{s.name}</button>)}</div>}
      <table className="sheet">
        <thead><tr><th aria-label="Row" />{C.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
        <tbody>{Array.from({ length: last }, (_, i) => i + 1).map((r) => {
          // A lone title runs across the row, as it does in a spreadsheet, instead of stretching column A.
          const title = typeof values.get("A" + r) === "string" && !hits.has("A" + r) && C.slice(1).every((c) => !values.has(c + r) && !hits.has(c + r));
          return <tr key={r}><th scope="row">{r}</th>{title ? <td colSpan={cols}>{show(values.get("A" + r))}</td> : C.map((c) => { const v = values.get(c + r); return <td key={c} className={(hits.has(c + r) ? "hit " : "") + (typeof v === "number" ? "r" : "")}>{show(v)}</td>; })}</tr>;
        })}</tbody>
      </table>
    </div>
  );
}
