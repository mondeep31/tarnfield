export type Span = [start: number, end: number];

/** Letters and digits only, with a map back to the original positions, so spacing and punctuation never stop a match. */
function squash(text: string) {
  let out = ""; const at: number[] = [];
  for (let i = 0; i < text.length; i++) { const c = text[i].normalize("NFKD").toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); for (const x of c) { out += x; at.push(i); } }
  return { out, at };
}
function all(hay: string, needle: string) { const hits: number[] = []; for (let i = hay.indexOf(needle); i >= 0; i = hay.indexOf(needle, i + 1)) hits.push(i); return hits; }

/** Where `quote` appears in `text`. Tries it whole, then line by line, since a form's text can be read in a different order.
    A very short quote such as "5" is highlighted only if it stands alone exactly once, because a wrong highlight is worse than none. */
export function locate(text: string, quote: string): Span[] {
  const { out, at } = squash(text);
  const find = (q: string): Span | null => {
    const n = squash(q).out; if (!n) return null;
    let hits = all(out, n);
    if (n.length < 4) {
      const word = /[\p{L}\p{N}.,$%/-]/u;
      hits = hits.filter((h) => { const a = at[h], b = at[h + n.length - 1]; return !(a > 0 && word.test(text[a - 1])) && !(b + 1 < text.length && word.test(text[b + 1])); });
      if (hits.length !== 1) return null;
    }
    if (!hits.length) return null;
    let from = at[hits[0]]; if (from > 0 && "$£€".includes(text[from - 1])) from--;
    return [from, at[hits[0] + n.length - 1] + 1];
  };
  const whole = find(quote);
  if (whole) return [whole];
  const lines = quote.split("\n").map((l) => l.trim()).filter(Boolean);
  return lines.length > 1 ? lines.map(find).filter((x): x is Span => !!x) : [];
}

/** Brings a highlight into the document panel without moving the page behind it. */
export function bringInto(el: Element | null | undefined, middle = true) {
  const box = el?.closest(".doc-body"); if (!el || !box) return;
  const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (!middle) return box.scrollTo({ top: box.scrollTop + a.top - b.top - 16 });
  if (a.top < b.top || a.bottom > b.bottom) box.scrollTop += a.top - b.top - (b.height - a.height) / 2;
  if (a.left < b.left || a.right > b.right) box.scrollLeft += a.left - b.left - (b.width - a.width) / 2;
}
