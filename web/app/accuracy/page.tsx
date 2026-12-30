"use client";
import Link from "next/link";
import useSWR from "swr";
import { useUser } from "@/components/shell";
import { ApiError, api } from "@/lib/api";
import { day } from "@/lib/time";

/** Written by api/evaluate.py. */
type Score = { error?: string; facts_right: number; facts_total: number; wrongly_verified: string[]; needs_a_person: string[]; items_missed: string[]; action_right: boolean; must_find_missed: string[] };
type Totals = { runs: number; failed: number; facts_right: number; facts_total: number; wrongly_verified: number; needs_a_person: number; items_missed: number; action_right: number; must_find_missed: number };
type Accuracy = { measured_at: string; runs_each: number; totals: Totals; submissions: { id: string; tests: string; must_find: string[]; runs: Score[] }[] };

export default function AccuracyPage() {
  const user = useUser();
  const { data, error, mutate } = useSWR("/accuracy", () => api<Accuracy>("/accuracy", user.id), { shouldRetryOnError: false });
  if (!data) return <div className="page record"><h1>Accuracy</h1>
    {!error ? <p className="meta after" role="status">Loading…</p> : <p className="after">{error.message} {(error as ApiError).status !== 404 && <button className="link" onClick={() => mutate()}>Try again</button>}</p>}
    {error && <p className="after"><Link href="/">Back to submissions</Link></p>}</div>;
  const t = data.totals, rows = data.submissions.filter((s) => s.runs.length);
  const sum = (runs: Score[], f: (r: Score) => number) => runs.reduce((n, r) => n + f(r), 0);
  const line = (r: { facts: string; silent: number; person: number; items: number; found: string; action: string }) => <>
    <td className="num">{r.facts}</td><td className={r.silent ? "num error" : "num"}>{r.silent}</td><td className="num">{r.person}</td><td className="num">{r.items}</td><td className="num">{r.found}</td><td className="num">{r.action}</td></>;
  const finds = sum(rows.flatMap((s) => s.runs.map((r) => ({ ...r, n: s.must_find.length }))), (r) => (r as Score & { n: number }).n);
  return (
    <div className="page accuracy">
      <h1>Accuracy</h1>
      <p className="title-note">The agents prepared {rows.length} sample files{data.runs_each > 1 ? `, ${data.runs_each} times each,` : ""} and the results were compared with answers written by hand. Measured {day(data.measured_at)}.</p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Results by file"><table>
        <thead><tr><th>File</th><th className="num">Facts right</th><th className="num">Wrong, shown as checked</th><th className="num">Left for a person</th><th className="num">Open items missed</th><th className="num">Past records found</th><th className="num">Recommendation right</th></tr></thead>
        <tbody>{rows.map((s) => <tr key={s.id}><td><b>{s.id}</b><p className="meta">{s.tests}</p>{s.runs.some((r) => r.error) && <p className="error">{s.runs.filter((r) => r.error).length} of {s.runs.length} runs gave no result</p>}</td>
          {line({ facts: `${sum(s.runs, (r) => r.facts_right)} of ${sum(s.runs, (r) => r.facts_total)}`, silent: sum(s.runs, (r) => r.wrongly_verified.length), person: sum(s.runs, (r) => r.needs_a_person.length), items: sum(s.runs, (r) => r.items_missed.length),
            found: s.must_find.length ? `${s.must_find.length * s.runs.length - sum(s.runs, (r) => r.must_find_missed.length)} of ${s.must_find.length * s.runs.length}` : "None to find", action: `${sum(s.runs, (r) => Number(r.action_right))} of ${s.runs.length}` })}</tr>)}</tbody>
        <tfoot><tr><th scope="row">All files</th>{line({ facts: `${t.facts_right} of ${t.facts_total}`, silent: t.wrongly_verified, person: t.needs_a_person, items: t.items_missed, found: `${finds - t.must_find_missed} of ${finds}`, action: `${t.action_right} of ${t.runs}` })}</tr></tfoot>
      </table></div>
    </div>
  );
}
