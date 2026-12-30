"use client";
import { useState } from "react";
import type { Source } from "@/lib/types";
import { LOCATIONS, SOV_TOTAL, total } from "@/lib/mock/documents";
import { money } from "@/lib/users";

/** Two bars on one scale: what the schedule adds up to, and what the application declares. Click a location to see its row. */
export function ValueGap({ onPick }: { onPick: (s: Source) => void }) {
  const [over, setOver] = useState<number | null>(null);
  const city = (l: (typeof LOCATIONS)[number]) => l[1].split(", ")[1].replace(/ [A-Z]{2}$/, "");
  const bar = (name: string, rows: (typeof LOCATIONS)[number][], start: number) => (
    <div className="gap-row"><span>{name}</span>
      <div className="gap-bar">{rows.map((l, i) => {
        const row = start + i + (i > 4 ? 1 : 0);
        return <button key={l[0]} className={i > 4 ? "extra" : undefined} style={{ width: `${(total(l) / SOV_TOTAL) * 100}%` }}
          aria-label={`${city(l)}, ${money(total(l))}. Show in the schedule`} onMouseEnter={() => setOver(LOCATIONS.indexOf(l))} onMouseLeave={() => setOver(null)} onFocus={() => setOver(LOCATIONS.indexOf(l))} onBlur={() => setOver(null)}
          onClick={() => onPick({ doc: "sov", ref: `Schedule, row ${row}`, marks: [`B${row}`, `K${row}`] })} />;
      })}</div>
      <b>{money(rows.reduce((s, l) => s + total(l), 0))}</b></div>
  );
  const l = over === null ? null : LOCATIONS[over];
  return (
    <figure className="gap" aria-label="Insured value by location, schedule against application">
      {bar("Schedule", [...LOCATIONS], 5)}{bar("Application", LOCATIONS.slice(0, 5), 5)}
      <figcaption>{l ? <>{city(l)}, {money(total(l))}. {over! > 4 ? "Only on the schedule." : "On both documents."}</> : <><i />Only on the schedule</>}</figcaption>
    </figure>
  );
}
