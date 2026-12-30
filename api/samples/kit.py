"""Drawing helpers shared by the sample generators. Output is the same bytes on every run."""
import io
import math
import os
import random
import re
import zipfile
from datetime import datetime
from pathlib import Path

os.environ["OPENPYXL_LXML"] = "False"  # One XML writer, whatever else is installed, so the bytes never change

import reportlab  # noqa: E402
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).parent
FONTS = Path(reportlab.__file__).parent / "fonts"
WHEN = datetime(2026, 12, 28, 9, 0)


def pdf(path: Path, story: list, wide: bool = False, footer: str | None = "", title: str = "") -> None:
    def foot(c: Canvas, doc) -> None:
        if footer is None:  # Nothing at all, so that a scanned page has no text layer
            return
        c.setFont("Helvetica", 7)
        c.setFillGray(0.4)
        c.drawString(46, 28, footer)
        c.drawRightString(doc.pagesize[0] - 46, 28, f"Page {doc.page}")

    doc = SimpleDocTemplate(str(path), pagesize=landscape(letter) if wide else letter, leftMargin=46, rightMargin=46, topMargin=44, bottomMargin=48, invariant=1, title=title or path.stem)
    doc.build(story, onFirstPage=foot, onLaterPages=foot)


def text(words: str, size: float = 9.5, bold: bool = False, font: str = "Helvetica", color=colors.black, align: int = 0, after: float = 6) -> Paragraph:
    face = {"Helvetica": ("Helvetica", "Helvetica-Bold"), "Times": ("Times-Roman", "Times-Bold"), "Courier": ("Courier", "Courier-Bold")}[font][bold]
    return Paragraph(words, ParagraphStyle("p", fontName=face, fontSize=size, leading=size * 1.35, textColor=color, alignment=align, spaceAfter=after))


def grid(rows: list[list], widths: list[float], *style, font: str = "Helvetica", size: float = 8.5) -> Table:
    return Table(rows, colWidths=widths, style=TableStyle([("FONT", (0, 0), (-1, -1), font, size), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), *style]), hAlign="LEFT")


def book(path: Path, fill) -> None:
    """Saves a workbook without the time of day in it, so a rerun gives the same file."""
    wb = Workbook()
    fill(wb)
    wb.properties.creator, wb.properties.created = "", WHEN
    raw = io.BytesIO()
    wb.save(raw)
    rezip(raw, path)


def rezip(raw: io.BytesIO, path: Path) -> None:
    """Writes an Office file again with fixed dates inside."""
    with zipfile.ZipFile(raw) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>2026-12-28T09:00:00Z", data)
            new.writestr(zipfile.ZipInfo(name, (2026, 12, 28, 9, 0, 0)), data, zipfile.ZIP_DEFLATED)


def dress(ws, head: int, widths: dict[str, float], fill: str | None = None, color: str = "000000", money: str = "#,##0") -> None:
    for c in ws[head]:
        if c.value is not None:
            c.font = Font(bold=True, color=color)
            c.alignment = Alignment(wrap_text=True, vertical="center")
            c.border = Border(bottom=Side(style="thin"))
            if fill:
                c.fill = PatternFill("solid", fgColor=fill)
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=head + 1):
        for c in row:
            if isinstance(c.value, int) and c.value >= 10_000:
                c.number_format = money


def scan(lines: list[tuple[str, str]], title: str, small: str, signer: str, seed: int) -> Image.Image:
    """A signed page that was printed and scanned: no text layer, a little crooked, grainy, but readable."""
    rng, w, h = random.Random(seed), 1275, 1650  # Letter at 150 dpi
    page = Image.new("L", (w, h), 250)
    d = ImageDraw.Draw(page)
    face = lambda name, size: ImageFont.truetype(str(FONTS / name), size)
    d.text((110, 120), title, font=face("VeraBd.ttf", 30), fill=30)
    d.text((110, 168), small, font=face("Vera.ttf", 18), fill=60)
    y = 250
    for label, value in lines:
        d.text((110, y), label, font=face("Vera.ttf", 20), fill=50)
        d.text((640, y - 3), value, font=face("Vera.ttf", 25), fill=25)
        d.line((110, y + 42, 1165, y + 42), fill=130, width=2)
        y += 74
    y += 30
    words = "I declare that the statements on this application are true to the best of my knowledge and that no material fact has been withheld."
    row = ""
    for word in words.split():
        if d.textlength(f"{row} {word}", font=face("Vera.ttf", 20)) > 1040:
            d.text((110, y), row, font=face("Vera.ttf", 20), fill=50)
            y, row = y + 32, ""
        row = f"{row} {word}".strip()
    d.text((110, y), row, font=face("Vera.ttf", 20), fill=50)
    y += 150
    pen = [(150 + t * 3.1, y - 28 * math.sin(t / 5.2) * math.exp(-t / 95) - 12 * math.sin(t / 2.1)) for t in range(110)]
    d.line(pen, fill=45, width=4, joint="curve")
    d.line((110, y + 38, 560, y + 38), fill=90, width=2)
    d.text((110, y + 48), f"Signed: {signer}", font=face("Vera.ttf", 18), fill=60)
    page = page.rotate(1.4, resample=Image.Resampling.BICUBIC, fillcolor=236)
    grain = Image.frombytes("L", (w, h), rng.randbytes(w * h)).filter(ImageFilter.GaussianBlur(0.7))
    page = Image.blend(page, grain, 0.17).filter(ImageFilter.GaussianBlur(0.6))
    d = ImageDraw.Draw(page)
    for _ in range(90):
        x, y, r = rng.randrange(w), rng.randrange(h), rng.choice([1, 1, 2])
        d.ellipse((x, y, x + r, y + r), fill=rng.randrange(60, 150))
    return page
