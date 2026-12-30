"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { useUser } from "@/components/shell";
import { markStarted } from "@/lib/draft";
import { EXAMPLES, fetchExample } from "@/lib/examples";
import { ACCEPT, MAX_ALL, MAX_FILES, Refused, check, size, upload } from "@/lib/upload";

type Pick = { file: File; problem: string };

export default function NewSubmission() {
  const user = useUser(), router = useRouter(), { mutate } = useSWRConfig();
  const [picks, setPicks] = useState<Pick[]>([]);
  const [over, setOver] = useState(false);
  const [sent, setSent] = useState<number | null>(null);
  const [problem, setProblem] = useState("");
  const stop = useRef<(() => void) | null>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => () => stop.current?.(), []);
  if (user.role !== "Underwriting assistant") return <div className="page record"><h1>New submission</h1><p className="after">An underwriting assistant adds new submissions. <Link href="/">Go back to submissions</Link></p></div>;

  const good = picks.filter((p) => !p.problem).map((p) => p.file), total = good.reduce((n, f) => n + f.size, 0);
  const wrong = good.length > MAX_FILES ? `Choose up to ${MAX_FILES} files` : total > MAX_ALL ? "These files are over 25 MB together" : "";
  const busy = sent !== null;
  const add = (list: FileList | null) => {
    if (!list?.length || busy) return;
    const next = [...picks];
    for (const file of list) {
      if (next.some((p) => p.file.name === file.name && p.file.size === file.size && p.file.lastModified === file.lastModified)) continue;
      next.push({ file, problem: check(file) || (next.some((p) => p.file.name === file.name) ? "Another file has the same name." : "") });
    }
    setPicks(next); setProblem("");
  };
  const example = async (id: string) => {
    setProblem("");
    try { const files = await fetchExample(id); setPicks(files.map((file) => ({ file, problem: "" }))); }
    catch (e) { setProblem(e instanceof TypeError ? "The example didn’t load. Check your connection and try again." : (e as Error).message); }
  };
  const send = async () => {
    setSent(0); setProblem("");
    const going = upload(good, user.id, setSent); stop.current = going.stop;
    try {
      const s = await going.done;
      stop.current = null; markStarted(s.id);
      await mutate(`/submissions/${encodeURIComponent(s.id)}`, s, { revalidate: false }); mutate("/submissions");
      router.push(`/submissions/${s.id}`);
    } catch (e) {
      // Each problem is shown once: beside its file, or under the button when it is about all of them.
      const files = e instanceof Refused ? e.files : [], shared = files.length > 1 && files.length === good.length && files.every((f) => f.problem === files[0].problem);
      const bad = new Map(shared ? [] : files.map((f) => [f.name, f.problem]));
      if (bad.size) setPicks((now) => now.map((p) => (bad.has(p.file.name) ? { ...p, problem: bad.get(p.file.name)! } : p)));
      setProblem(shared ? files[0].problem.replace(/^This file is/, "Each of these files is").replace(/^This file/, "Each of these files") : bad.size ? "" : (e as Error).message); setSent(null); stop.current = null;
    }
  };
  return (
    <div className="page record">
      <nav className="top" aria-label="File"><Link href="/">Submissions</Link></nav>
      <h1>New submission</h1>
      <p className="title-note">Add everything the broker sent. Use invented data, not a real customer’s: Claude reads the files, and they are deleted after 7 days. The record of what was read and decided is kept.</p>

      <label className={over ? "drop over" : "drop"} aria-disabled={busy}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
        <input ref={input} className="sr" type="file" multiple accept={ACCEPT.join(",")} disabled={busy} aria-describedby="limits" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        <span><b>Choose files</b> or drop them here</span>
      </label>
      <p className="meta" id="limits">PDF, Excel, CSV, Word, images, emails or text. Up to 10 files, 10 MB each, 25 MB and 60 pages together.</p>
      <p className="examples"><span>No files to hand? Use an example:</span> {EXAMPLES.map((x) => <button key={x.id} className="link" disabled={busy} onClick={() => example(x.id)}>{x.name}</button>)}</p>

      {picks.length > 0 && <ul className="picked" aria-label="Chosen files">{picks.map((p) => (
        <li key={p.file.name + p.file.lastModified}><div><span className={p.problem ? "muted" : undefined}>{p.file.name}</span>{p.problem && <p className="error" role="alert">{p.problem}</p>}</div>
          <span className="meta">{p.problem ? "Left out" : size(p.file.size)}</span>
          <button className="link" disabled={busy} aria-label={`Remove ${p.file.name}`} onClick={() => { setPicks(picks.filter((x) => x !== p)); setProblem(""); input.current?.focus(); }}>Remove</button></li>
      ))}</ul>}
      <div className="submit">
        {busy ? <><progress value={sent < 1 ? sent : undefined} aria-label="Upload" /><span className="meta" role="status">{sent < 1 ? `Sending, ${Math.round(sent * 100)}%` : "Checking the files…"}</span><button className="link" onClick={() => stop.current?.()}>Stop</button></>
          : <><button className="button primary" disabled={!good.length || !!wrong} onClick={send}>Prepare submission</button>{(wrong || problem) ? <span className="error" role="alert">{wrong || problem}</span> : good.length > 0 && good.length < picks.length && <span className="meta">{good.length === 1 ? "1 file" : `${good.length} files`} will be sent, without the ones left out</span>}</>}
      </div>
    </div>
  );
}
