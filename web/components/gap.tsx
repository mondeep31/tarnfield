import type { ValueBar } from "@/lib/types";
import { money } from "@/lib/users";

/** What two documents say the property is worth, on one scale. Parts that only one of them has are picked out. */
export function ValueGap({ bars }: { bars: ValueBar[] }) {
  const max = Math.max(...bars.map((b) => b.total), 1);
  const extra = bars.find((b) => b.extra_from !== null && b.extra_from < b.parts.length);
  return (
    <figure className="gap">
      {bars.map((b) => <div className="gap-row" key={b.label}><span>{b.label}</span>
        <div className="gap-bar" aria-hidden="true">{b.parts.map((p, i) => <i key={i} title={money(p)} className={b.extra_from !== null && i >= b.extra_from ? "extra" : undefined} style={{ width: `${(p / max) * 100}%` }} />)}</div>
        <b>{money(b.total)}</b></div>)}
      {extra && <figcaption><i />{money(extra.parts.slice(extra.extra_from!).reduce((a, b) => a + b, 0))} only on the {extra.label.toLowerCase()}</figcaption>}
    </figure>
  );
}
