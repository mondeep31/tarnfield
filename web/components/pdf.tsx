"use client";
import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { bringInto, locate } from "@/lib/quote";
import type { Source } from "@/lib/types";

type Box = { left: number; top: number; width: number; height: number };
type Page = { page: PDFPageProxy; ratio: number; text: string; boxes: Box[] };

async function open(data: ArrayBuffer) {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  return pdfjs.getDocument({ data: data.slice(0), wasmUrl: "/pdfjs/wasm/", standardFontDataUrl: "/pdfjs/standard_fonts/", cMapUrl: "/pdfjs/cmaps/", iccUrl: "/pdfjs/iccs/" }).promise;
}

/** Reads a page and finds the quote on it. Boxes are fractions of the page, so they hold at any size. */
async function read(doc: PDFDocumentProxy, n: number, quote: string): Promise<Page> {
  const page = await doc.getPage(n), view = page.getViewport({ scale: 1 });
  const items = (await page.getTextContent()).items.filter((i) => "str" in i);
  let text = ""; const starts = items.map((i) => { const s = text.length; text += i.str + (i.hasEOL ? "\n" : " "); return s; });
  const boxes: Box[] = [];
  for (const [a, b] of quote ? locate(text, quote) : []) items.forEach((i, k) => {
    const from = Math.max(a - starts[k], 0), to = Math.min(b - starts[k], i.str.length);
    if (from >= to || !i.str.trim()) return;
    const [, , c, d, x, y] = i.transform as number[], size = Math.hypot(c, d);
    const [x1, y1] = view.convertToViewportPoint(x + (i.width * from) / i.str.length, y - size * 0.25) as number[];
    const [x2, y2] = view.convertToViewportPoint(x + (i.width * to) / i.str.length, y + size * 0.95) as number[];
    boxes.push({ left: Math.min(x1, x2) / view.width, top: Math.min(y1, y2) / view.height, width: Math.abs(x2 - x1) / view.width, height: Math.abs(y2 - y1) / view.height });
  });
  return { page, ratio: view.height / view.width, text, boxes };
}

export function Pdf({ data, source, onLocated }: { data: ArrayBuffer; source: Source; onLocated: (found: boolean) => void }) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [pages, setPages] = useState<Page[]>([]);
  const [failed, setFailed] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let live = true, opened: PDFDocumentProxy | undefined;
    open(data).then((d) => { opened = d; if (live) setDoc(d); else d.loadingTask.destroy(); }, () => live && setFailed(true));
    return () => { live = false; opened?.loadingTask.destroy(); };
  }, [data]);
  useEffect(() => {
    if (!doc) return;
    let live = true;
    (async () => {
      const at = (n: number, q: string) => read(doc, n, q);
      const wanted = source.page && source.page <= doc.numPages ? source.page : null;
      let list = await Promise.all(Array.from({ length: doc.numPages }, (_, i) => at(i + 1, !wanted || wanted === i + 1 ? source.quote : "")));
      const first = list.findIndex((p) => p.boxes.length);
      list = list.map((p, i) => (i === first ? p : { ...p, boxes: [] }));
      if (!live) return;
      setPages(list); onLocated(first >= 0);
      requestAnimationFrame(() => {
        const page = box.current?.children[first >= 0 ? first : (wanted ?? 1) - 1];
        bringInto(page?.querySelector(".pdf-hit") ?? page, first >= 0);
      });
    })().catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [doc, source.file, source.page, source.quote]);
  if (failed) return <p className="doc-note">This file can’t be shown here. Download it to open it.</p>;
  if (!pages.length) return <p className="doc-note">Opening the file…</p>;
  return <div ref={box} className="pdf">{pages.map((p, i) => <PageView key={i} p={p} n={i + 1} of={pages.length} />)}</div>;
}

function PageView({ p, n, of }: { p: Page; n: number; of: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const holder = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = holder.current!; let task: ReturnType<PDFPageProxy["render"]> | undefined, last = 0;
    const draw = () => {
      const width = Math.round(el.clientWidth * Math.min(devicePixelRatio || 1, 2));
      if (!width || width === last || !canvas.current) return;
      last = width; task?.cancel();
      // Drawn off screen first, so resizing never flashes white.
      const sheet = document.createElement("canvas"), view = p.page.getViewport({ scale: width / p.page.getViewport({ scale: 1 }).width });
      sheet.width = width; sheet.height = Math.round(view.height);
      task = p.page.render({ canvas: sheet, viewport: view });
      task.promise.then(() => { const c = canvas.current; if (!c) return; c.width = sheet.width; c.height = sheet.height; c.getContext("2d")!.drawImage(sheet, 0, 0); }, () => { /* cancelled by a newer size */ });
    };
    const size = new ResizeObserver(draw);
    const seen = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { seen.disconnect(); size.observe(el); } }, { rootMargin: "600px" });
    seen.observe(el);
    return () => { seen.disconnect(); size.disconnect(); task?.cancel(); };
  }, [p.page]);
  return (
    <section ref={holder} className="pdf-page" style={{ aspectRatio: `1 / ${p.ratio}` }} aria-label={`Page ${n} of ${of}`}>
      <canvas ref={canvas} aria-hidden="true" />
      {p.boxes.map((b, i) => <i key={i} className="pdf-hit" style={{ left: `${b.left * 100}%`, top: `${b.top * 100}%`, width: `${b.width * 100}%`, height: `${b.height * 100}%` }} />)}
      <p className="sr">{p.text || "This page is a picture, so its words can’t be read aloud."}</p>
    </section>
  );
}
