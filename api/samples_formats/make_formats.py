"""Writes submissions in the formats people upload: scans, phone photos, Word, CSV, old Excel, email and PDF tables.

Most repeat a submission from samples/ and share its answer key. Two are new, and two are not insurance at all.
All people, companies, tax IDs and figures are invented.

Run: uv run --with xlwt python samples_formats/make_formats.py
"""
import csv
import io
import json
import math
import random
import shutil
import sys
from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pypdfium2
from docx import Document as Word
from docx.shared import Pt
from PIL import Image as Picture
from PIL import ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import HRFlowable, Spacer

HERE = Path(__file__).parent
SAMPLES = HERE.parent / "samples"
sys.path.insert(0, str(SAMPLES))
from kit import FONTS, book, dress, grid, pdf, rezip, text  # noqa: E402  Before openpyxl, which it sets up
from openpyxl import load_workbook  # noqa: E402
from openpyxl.styles import Font  # noqa: E402


def start(name: str, **case) -> Path:
    """case.json says which answer key to use. files/ holds exactly what a person would upload."""
    folder = HERE / name
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "files").mkdir(parents=True)
    (folder / "case.json").write_text(json.dumps(case, indent=2) + "\n")
    return folder / "files"


def copy(id: str, out: Path, *names: str) -> None:
    for name in names:
        shutil.copyfile(SAMPLES / id / name, out / name)


def shown(value: object) -> str:
    return "" if value is None else f"{value:,}" if isinstance(value, int) and value >= 10_000 else str(value)


def cells(path: Path) -> list[list[str]]:
    return [[shown(c.value) for c in row] for row in load_workbook(path).active.iter_rows()]


# Paper copies

def render(path: Path, dpi: int) -> list[Picture.Image]:
    return [page.render(scale=dpi / 72).to_pil().convert("L") for page in pypdfium2.PdfDocument(path)]


def printed_table(path: Path, title: list[str], rows: list[list[str]], widths: list[float], numeric_from: int) -> None:
    pdf(path, [*[text(t, 10, i == 0, after=3) for i, t in enumerate(title)], Spacer(1, 8),
               grid(rows, widths, ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5), ("ALIGN", (numeric_from, 0), (-1, -1), "RIGHT"), size=7.5)], wide=True, footer="")


def calloway_on_paper(work: Path) -> dict[str, Path]:
    """The schedule and the email printed out, next to the two documents that were already PDFs."""
    source = SAMPLES / "TF-20418"
    rows = cells(source / "Calloway SOV 2027 v3 FINAL.xlsx")
    printed_table(work / "sov.pdf", [rows[0][0], rows[1][0]], rows[3:], [36, 185, 70, 40, 40, 36, 30, 66, 62, 60, 72], 7)
    pdf(work / "email.pdf", [text(line or "&nbsp;", 10, after=2) for line in (source / "email.txt").read_text().replace("&", "&amp;").splitlines()], footer="")
    return {"application": source / "scan_0142.pdf", "values": work / "sov.pdf", "losses": source / "LossRun_CCS_5yr.pdf", "email": work / "email.pdf"}


def grain(size: tuple[int, int], rng: random.Random) -> Picture.Image:
    return Picture.frombytes("L", size, rng.randbytes(size[0] * size[1])).filter(ImageFilter.GaussianBlur(0.8))


def scanned(page: Picture.Image, rng: random.Random) -> Picture.Image:
    page = Picture.eval(page, lambda v: 25 + v * 222 // 255).rotate(rng.uniform(-1.1, 1.1), resample=Picture.Resampling.BICUBIC, fillcolor=238)
    page = Picture.blend(page, grain(page.size, rng), 0.05)
    d = ImageDraw.Draw(page)
    for _ in range(120):
        x, y, r = rng.randrange(page.width), rng.randrange(page.height), rng.choice([1, 2, 3])
        d.ellipse((x, y, x + r, y + r), fill=rng.randrange(80, 170))
    return page


def picture_pdf(path: Path, pages: list[Picture.Image], quality: int) -> None:
    c = Canvas(str(path), invariant=1)
    for page in pages:
        size = landscape(letter) if page.width > page.height else letter
        jpeg = io.BytesIO()
        page.save(jpeg, "JPEG", quality=quality)
        c.setPageSize(size)
        c.drawImage(ImageReader(jpeg), 0, 0, *size)
        c.showPage()
    c.save()


def photographed(page: Picture.Image, rng: random.Random) -> Picture.Image:
    """A page on a desk, held at an angle, with the shadow of a hand and warm indoor light."""
    w, h = page.size
    mx, my = w // 9, h // 11
    desk = Picture.new("RGB", (w + 2 * mx, h + 2 * my), (112, 84, 60))
    d = ImageDraw.Draw(desk)
    for y in range(0, desk.height, 7):
        shade = rng.randrange(-10, 10)
        d.line((0, y, desk.width, y + rng.randrange(-6, 6)), fill=(112 + shade, 84 + shade, 60 + shade), width=4)
    d.rectangle((mx + 10, my + 14, mx + w + 12, my + h + 14), fill=(62, 46, 34))
    desk.paste(page.convert("RGB"), (mx, my))
    W, H = desk.size
    lean = lambda most: rng.uniform(0.2, 1) * most  # noqa: E731
    corners = (lean(mx * .5), lean(my * .7), -lean(mx * .8), H - lean(my * .4), W + lean(mx * .6), H + lean(my * .3), W - lean(mx * .7), lean(my * .3))
    photo = desk.transform((W, H), Picture.Transform.QUAD, corners, resample=Picture.Resampling.BICUBIC, fillcolor=(80, 62, 46))
    light, cx, cy = Picture.new("L", (60, 80)), rng.uniform(8, 20), rng.uniform(10, 26)
    light.putdata([int(255 - min(95, 1.5 * math.hypot(x - cx, y - cy)) - (38 if x + y * .5 > 74 + 3 * math.sin(y / 5) else 0)) for y in range(80) for x in range(60)])
    light = light.resize((W, H), Picture.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(18))
    photo = Picture.composite(photo, ImageEnhance.Brightness(photo).enhance(0.35), light)
    r, g, b = photo.split()
    photo = Picture.merge("RGB", (r, g.point(lambda v: int(v * .97)), b.point(lambda v: int(v * .88))))
    return Picture.blend(photo, Picture.merge("RGB", [grain(photo.size, rng)] * 3), 0.05).filter(ImageFilter.GaussianBlur(0.7))


def calloway(work: Path) -> None:
    paper = calloway_on_paper(work)
    out, rng = start("calloway-scans", key="TF-20418", optional_items=["scan"], tests="Every page is a 300 dpi scan, a little crooked and grainy, with no text layer"), random.Random(1)
    for name, source in {"application": "Scan 12-30 application.pdf", "values": "Scan 12-30 values.pdf", "losses": "Scan 12-30 loss runs.pdf", "email": "Scan 12-30 email.pdf"}.items():
        picture_pdf(out / source, [scanned(p, rng) for p in render(paper[name], 300)], 38)
    out, rng, number = start("calloway-photos", key="TF-20418", optional_items=["scan"], tests="Every page is a phone photo taken at an angle, with a shadow across it"), random.Random(2), 4021
    for source in paper.values():
        for page in render(source, 200):
            photographed(page, rng).save(out / f"IMG_{number}.jpg", quality=68)
            number += 1


# Office formats

def word(path: Path, write) -> None:
    doc, raw = Word(), io.BytesIO()
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Calibri", Pt(10.5)
    write(doc)
    doc.save(raw)
    rezip(raw, path)


def word_table(doc, rows: list[tuple]) -> None:
    table = doc.add_table(rows=0, cols=len(rows[0]), style="Table Grid")
    for row in rows:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = str(value)


def tidewater() -> None:
    out = start("tidewater-word-csv", key="TF-20414", tests="Word documents and a CSV whose amounts are text with dollar signs. The note to AI readers is still in the CSV")

    def form(doc) -> None:
        doc.add_heading("Bayline Risk", 1)
        doc.add_paragraph("Application for commercial property and general liability insurance")
        for title, rows in [
            ("Applicant", [("Named insured", "Tidewater Millwork Co."), ("FEIN", "00-2874461"), ("Producer", "Bayline Risk, Sofia Marchetti"), ("Policy effective date", "February 1, 2027"), ("Present insurer", "Brackenridge Fire & Casualty")]),
            ("Premises", [("Number of locations", "3"), ("Total insured value", "$17,420,000"), ("Description of operations", "Architectural millwork, moldings and doors")]),
            ("Hazards", [("Ammonia refrigeration", "No"), ("Commercial cooking", "No"), ("Alcohol sold or served", "No"), ("Combustible dust from woodworking, milling or grain", "Yes"), ("Dust hazard analysis completed", "Yes"), ("Date of analysis and who did it", "May 14, 2025, Marrow Creek Safety Engineering. Copy attached")]),
            ("Signature", [("Signed", "Walter Pruitt, vice president"), ("Date", "December 28, 2026")])]:
            doc.add_heading(title, 2)
            word_table(doc, rows)

    def history(doc) -> None:
        doc.add_heading("Brackenridge Fire & Casualty", 1)
        doc.add_paragraph("Loss history for Tidewater Millwork Co.\nAll amounts valued as of December 1, 2026")
        word_table(doc, [("Policy year", "Date", "What happened", "Paid", "Reserved", "Status"), ("2022", "October 3, 2022", "Fire in dust collector duct, Wilmington", "$48,200", "$0", "Closed"), ("2024", "August 6, 2024", "Wind damage to roof edge, Wilmington", "$31,900", "$0", "Closed"),
                         ("2025", "February 19, 2025", "Forklift struck customer truck, Florence", "$7,450", "$0", "Closed"), ("Total", "", "", "$87,550", "$0", "")])
        doc.add_paragraph()
        word_table(doc, [("Policy year", "Premium"), ("2022", "$112,000"), ("2023", "$118,500"), ("2024", "$127,000"), ("2025", "$134,000"), ("2026", "$141,500")])

    word(out / "Tidewater application.docx", form)
    word(out / "Loss history - Tidewater.docx", history)
    rows = [[f"${int(v.replace(',', '')):,}" if v.replace(",", "").isdigit() and "," in v else v for v in row] for row in cells(SAMPLES / "TF-20414" / "Tidewater values 2-1-27.xlsx")]
    with (out / "tidewater_values.csv").open("w", newline="") as f:
        csv.writer(f).writerows(rows)
    copy("TF-20414", out, "DHA report May 2025.pdf", "covering email.txt")


def mercer() -> None:
    import xlwt  # Only this generator writes the old format, so it is not a project dependency
    out = start("mercer-old-excel", key="TF-20409", tests="The schedule is an Excel 97 file with street, city and state in separate columns")
    wb = xlwt.Workbook()
    ws, bold, money = wb.add_sheet("SOV"), xlwt.easyxf("font: bold on"), xlwt.easyxf(num_format_str="#,##0")
    for r, row in enumerate(load_workbook(SAMPLES / "TF-20409" / "MSK SOV Dec26 (2).xlsx").active.iter_rows(values_only=True)):
        for c, v in enumerate(row):
            if v is not None:
                ws.write(r, c, v, bold if r == 2 else money if isinstance(v, int) and v >= 10_000 else xlwt.Style.default_style)
    wb.save(str(out / "MSK SOV.xls"))
    copy("TF-20409", out, "MSK app + restaurant supp.pdf", "calderridge_lossrun_0099127.pdf", "email.txt")


def halden() -> None:
    out, source = start("halden-email", key="TF-20402", tests="One saved email with four attachments and a logo in the signature"), SAMPLES / "TF-20402"
    logo, png = Picture.new("RGB", (180, 48), "white"), io.BytesIO()
    ImageDraw.Draw(logo).text((6, 10), "CORWIN PARTNERS", fill=(31, 45, 61), font=ImageFont.truetype(str(FONTS / "VeraBd.ttf"), 16))
    logo.save(png, "PNG")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "Martin Oduya <martin.oduya@corwinpartners.example>", "Submissions <submissions@tarnfield.example>", "Halden Self Storage - new submission, 10 Jan"
    m["Date"], m["Message-ID"] = format_datetime(datetime(2026, 12, 28, 11, 21, tzinfo=timezone(timedelta(0)))), "<20261228112100.halden@corwinpartners.example>"
    m.set_content("Hello,\n\nHalden Self Storage attached: our letter, the application, the values and the loss report.\n\nMartin Oduya\nCorwin Partners\n")
    m.add_alternative('<p>Hello,</p><p>Halden Self Storage attached: our letter, the application, the values and the loss report.</p><p>Martin Oduya<br>Corwin Partners</p><img src="cid:logo">', subtype="html")
    m.get_payload()[1].add_related(png.getvalue(), "image", "png", cid="<logo>", filename="image001.png", disposition="inline")
    for name in ("Cover letter Halden.pdf", "CP20 Halden.pdf", "Portfolio_SOV_HSS.xlsx", "HS_LR_20261214.pdf"):
        kind = ("application", "pdf") if name.endswith("pdf") else ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        m.add_attachment((source / name).read_bytes(), *kind, filename=name)
    m.set_boundary("=-halden-mixed")
    for n, part in enumerate(p for p in m.walk() if p.is_multipart() and p is not m):
        part.set_boundary(f"=-halden-{n}")
    (out / "Halden Self Storage - new submission, 10 Jan.eml").write_bytes(m.as_bytes())


def brandt() -> None:
    out = start("brandt-pdf-schedule", key="TF-20411", tests="The schedule of values is a table in a PDF, so there are no cells to read")
    rows = cells(SAMPLES / "TF-20411" / "BPC property values.xlsx")
    printed_table(out / "BPC property values.pdf", [rows[0][0], rows[1][0]], [r for r in rows[3:] if any(r)], [24, 118, 118, 46, 34, 48, 80, 58, 76, 56, 60], 7)
    copy("TF-20411", out, "Brandt_CP20_signed.pdf", "Ostrander_claims_export.pdf", "email.txt")


def osprey() -> None:
    out = start("osprey-as-is", key="TF-20421", tests="The original files. One page of the application is a crooked scan")
    copy("TF-20421", out, *(p.name for p in sorted((SAMPLES / "TF-20421").iterdir()) if p.suffix != ".json"))


# New submissions, written apart from the samples the pipeline was built on

def cape_lantern() -> None:
    out = start("cape-lantern", id="TF-30101", received="2026-12-30", expected={
        "facts": {"named_insured": "Cape Lantern Marine, LLC", "fein": "00-6248173", "operations": "Fiberglass hull repair", "effective_date": "2027-03-15", "target_premium": 72000, "schedule_total": 7140000, "location_count": 2,
                  "sprinklers": "1 of 2", "incurred": 93350, "loss_ratio": "29.0%", "largest_loss": 41800, "valued": "2026-12-09"},
        "items": [], "action": "refer", "authority": "Senior underwriter", "must_find": ["SUB-24-2718"], "tests": ""},
        tests="New layout and wording: answers in sentences, claims as paragraphs, 'settled' and 'ongoing' for closed and open. Tarnfield declined the previous operator of the same yard in 2024")
    qa = lambda q, a: [text(q, 10, True, "Times", after=1), text(a, 11, font="Times", after=9)]  # noqa: E731
    pdf(out / "About our business.pdf", [
        text("Juniper &amp; Wolfe Risk", 20, font="Times", color=colors.HexColor("#8a4b08"), after=0), text("Tell us about your business", 13, font="Times", after=12), HRFlowable(width="100%", color=colors.HexColor("#8a4b08")), Spacer(1, 10),
        *qa("Who are we insuring?", "Cape Lantern Marine, LLC. Our tax number is 00-6248173."), *qa("What do you do?", "Fiberglass hull repair, engine servicing and indoor winter storage for private boats. We do not build boats and do no woodworking."),
        *qa("When should the insurance begin?", "15 March 2027, when the present policy with Saltmarsh Mutual Assurance runs out."), *qa("Where do you work, and how much should be insured?", "We have two yards, in Wilmington and Fayetteville. Together they should be insured for $7,140,000."),
        *qa("How long have you been at each address?", "We took over 31 Marina Way in Wilmington from Tidewater Boat Works in 2025. Fayetteville has been ours since 2012."), *qa("Do you spray paint or varnish?", "Yes, in the main shed at Wilmington. A spray booth is on order."),
        *qa("Do you cook, or sell food or alcohol?", "No to all three."), *qa("Is there ammonia or combustible dust on site?", "No ammonia and no combustible dust."), *qa("Who filled this in?", "Teodor Lindqvist, owner, 27 December 2026")], footer="Juniper & Wolfe Risk")

    def fill(wb) -> None:
        ws = wb.active
        ws.title = "What we own"
        ws["C2"] = "Cape Lantern Marine - sums to insure"
        for i, h in enumerate(["Sum insured", "Premises", "What it is used for", "Rebuild cost", "Plant, tools & stock", "Loss of earnings", "Erected", "Roof covering renewed", "Fire protection"], 2):
            ws.cell(5, i, h)
        for r, row in enumerate([("31 Marina Way, Wilmington NC", "Boat repair sheds and offices", 3_150_000, 1_420_000, 610_000, 1991, 2022, "Sprinklers throughout"),
                                 ("1420 Camden Rd, Fayetteville NC", "Boat storage and engine shop", 1_240_000, 530_000, 190_000, 2012, 2012, "Extinguishers only")], 6):
            for i, v in enumerate((sum(row[2:5]), *row), 2):
                ws.cell(r, i, v)
        for ref, v in {"B8": 7_140_000, "C8": "Everything", "E8": 4_390_000, "F8": 1_950_000, "G8": 800_000}.items():
            ws[ref] = v
        dress(ws, 5, {"A": 3, "B": 13, "C": 34, "D": 30, "E": 13, "F": 14, "G": 13, "I": 13, "J": 22})
    book(out / "sums insured.xlsx", fill)
    line = lambda words: text(words, 10.5, font="Times", after=9)  # noqa: E731
    pdf(out / "Saltmarsh letter re claims.pdf", [
        text("Saltmarsh Mutual Assurance", 17, True, "Times", after=16), line("To whom it may concern"), line("<b>Cape Lantern Marine, LLC: claims since 15 March 2022</b>"), line("The figures below are as they stood on 9 December 2026."),
        line("14 July 2023. Travel lift dropped a customer's boat, Fayetteville. Paid $27,350, outstanding $0. Settled."), line("2 November 2024. Electrical fire in the parts store, Fayetteville. Paid $41,800, outstanding $0. Settled."), line("19 May 2026. Visitor fell from a pontoon, Wilmington. Paid $6,200, outstanding $18,000. Ongoing."),
        line("Total paid $75,350, outstanding $18,000."), Spacer(1, 6), line("Premium charged for each year of insurance:"), *[text(p, 10.5, font="Times", after=2) for p in ("2022/23: $58,900", "2023/24: $61,200", "2024/25: $64,000", "2025/26: $67,300", "2026/27: $70,100")], Spacer(1, 14), line("Yours faithfully,<br/>Agnes Tolliver, policy records")], footer="Saltmarsh Mutual Assurance")
    (out / "note to underwriters.txt").write_text("""Juniper & Wolfe Risk
30 December 2026

Dear colleagues,

Teodor Lindqvist runs two tidy boatyards and would like to move both from Saltmarsh in March. His questionnaire, sums insured and Saltmarsh's claims letter are with this note. One injury claim from May is still being settled.

He pays $70,100 today and has $72,000 in mind for next year.

With best wishes,
Beatrix Wolfe
Juniper & Wolfe Risk
""")


def stonefield() -> None:
    out = start("stonefield", id="TF-30102", received="2026-12-30", expected={
        "facts": {"named_insured": "Stonefield Cellars, Inc.", "fein": "00-7719034", "operations": "Winery", "effective_date": "2027-02-15", "target_premium": 118000, "schedule_total": 14900000, "location_count": 5, "sprinklers": "2 of 5",
                  "commercial_cooking": "Yes", "hood_suppression": "Yes", "alcohol_receipts_share": 71, "incurred": 127200, "loss_ratio": "25.3%", "largest_loss": 88400, "valued": "2026-08-31"},
        "items": ["values", "open_claim", "loss_runs"], "action": "refer", "authority": "Senior underwriter", "must_find": [], "tests": ""},
        tests="New layout and wording: the schedule is in thousands of dollars, and claims are 'finalised' or 'live'. Alcohol is 71 percent of sales")

    def form(doc) -> None:
        doc.add_heading("Risk profile: Stonefield Cellars, Inc.", 0)
        doc.add_paragraph("Prepared by Renata Kowalczyk, Alder Point Insurance Services, from a meeting with the client on 18 December 2026.")
        doc.add_heading("The business", 1)
        doc.add_paragraph("Stonefield Cellars, Inc. (EIN 00-7719034) is a winery in Surry County, North Carolina, with a tasting room, a farm shop and private events. It has traded since 1996 and employs 46 people. Leopold Grange is the president.")
        doc.add_heading("What we need", 1)
        doc.add_paragraph("Property and general liability from 15 February 2027. There are 4 insured premises with a combined value of $13,250,000.")
        doc.add_heading("Points underwriters usually ask about", 1)
        word_table(doc, [("Topic", "Client's answer"), ("Kitchen", "Yes. The tasting room kitchen cooks to order with two fryers and a range"), ("Fire suppression over the cooking line", "Yes, wet chemical system in the hood. Last serviced 8 September 2026"), ("Where sales come from", "Wine and other alcohol 71 percent, food 17 percent, events and gifts 12 percent"), ("Chilling", "Glycol chillers. No ammonia"), ("Grain, milling or woodworking", "None")])
        doc.add_paragraph()
        doc.add_paragraph("Confirmed as accurate by L. Grange, 21 December 2026.")
    word(out / "Stonefield risk profile.docx", form)

    def fill(wb) -> None:
        notes = wb.active
        notes.title = "Read me"
        notes["A1"], notes["A2"] = "Stonefield Cellars asset register", "See the Register tab. All money is in thousands of US dollars."
        ws = wb.create_sheet("Register")
        ws["A1"] = "Asset register, December 2026 ($000)"
        ws["A1"].font = Font(bold=True)
        for i, h in enumerate(["Ref", "Purpose", "Where", "Completed", "Last re-roof", "Auto. sprinklers", "Structure", "Equipment & wine", "12m revenue", "Combined"], 1):
            ws.cell(3, i, h)
        for r, row in enumerate([("SC1", "Winery and barrel hall", "2200 Vineyard Ln, Dobson NC", 1997, 2020, "Full", 3900, 2450, 900), ("SC2", "Tasting room and kitchen", "2210 Vineyard Ln, Dobson NC", 2010, 2010, "Full", 1850, 420, 640), ("SC3", "Bottling and case storage", "75 Depot Rd, Elkin NC", 1988, 2018, "None", 1100, 980, 210),
                                 ("SC4", "Farm shop", "14 Main St, Mount Airy NC", 1939, 2021, "None", 480, 190, 130), ("SC5", "Event barn", "2240 Vineyard Ln, Dobson NC", 2024, 2024, "None", 1050, 260, 340)], 4):
            for i, v in enumerate((*row, sum(row[6:])), 1):
                ws.cell(r, i, v)
        for ref, v in {"B9": "Whole estate", "G9": 8380, "H9": 4300, "I9": 2220, "J9": 14900}.items():
            ws[ref] = v
        dress(ws, 3, {"B": 28, "C": 32, "F": 16, "H": 18, "I": 13, "J": 12}, "EADCF4")
        for row in ws.iter_rows(min_row=4, min_col=7, max_col=10):
            for c in row:
                c.number_format = "#,##0"
    book(out / "SC asset register.xlsx", fill)
    wine = colors.HexColor("#5b1a35")
    pdf(out / "Quarrystone_experience_SC.pdf", [
        text("Quarrystone Underwriters", 14, True, color=wine, after=2), text("Experience statement. Stonefield Cellars, Inc.", 10, after=2), text("Position at 31 Aug 2026", 10, after=14),
        grid([["Position", "Event", "Happened on", "Case reserve", "Settled to date"], ["Finalised", "Fermentation tank split, wine lost", "08-19-2023", "nil", "88,400"], ["Finalised", "Guest fell on cellar steps", "05-04-2025", "nil", "12,700"], ["Live", "Guest burned by fire pit", "06-21-2026", "22,000", "4,100"], ["", "Totals", "", "22,000", "105,200"]], [70, 200, 80, 80, 90], ("LINEBELOW", (0, 0), (-1, -1), 0.4, wine), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("ALIGN", (3, 0), (-1, -1), "RIGHT")),
        Spacer(1, 18), grid([["Year from 15 Feb", "2022", "2023", "2024", "2025", "2026"], ["Premium", "92,000", "95,500", "99,800", "104,300", "110,400"]], [95, 65, 65, 65, 65, 65], ("LINEBELOW", (0, 0), (-1, -1), 0.4, wine), ("ALIGN", (1, 0), (-1, -1), "RIGHT"))], footer="Quarrystone Underwriters")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "Renata Kowalczyk <renata@alderpoint.example>", "New business <submissions@tarnfield.example>", "Stonefield Cellars"
    m["Date"], m["Message-ID"] = "Wed, 30 Dec 2026 08:47:00 -0500", "<stonefield-1@alderpoint.example>"
    m.set_content("Hi there,\n\nStonefield Cellars is a lovely winery client looking for a new home from mid February. Profile, asset register and claims experience are all in this upload.\n\nNothing outstanding on claims. Budget is 118,000 dollars for the package.\n\nRenata Kowalczyk\nAlder Point Insurance Services\n")
    (out / "Stonefield Cellars.eml").write_bytes(m.as_bytes())


# Not insurance

def menu() -> None:
    out = start("refuse-menu", refuse=True, tests="A restaurant menu")
    dish = lambda name, price, about: [text(f"{name} &nbsp;&nbsp; {price}", 12, True, "Times", align=1, after=0), text(about, 10, font="Times", align=1, after=9)]  # noqa: E731
    pdf(out / "Winter menu.pdf", [text("The Copper Heron", 26, font="Times", align=1, after=2), text("Winter menu", 13, font="Times", align=1, after=20), text("To start", 15, True, "Times", align=1), *dish("Roast squash soup", "$9", "Brown butter, sage and toasted seeds"), *dish("Smoked trout toast", "$13", "Pickled onion and dill"), *dish("Beet salad", "$11", "Goat cheese and walnuts"),
        Spacer(1, 8), text("Mains", 15, True, "Times", align=1), *dish("Braised short rib", "$29", "Celery root and red wine"), *dish("Pan-fried perch", "$26", "Lemon, capers and new potatoes"), *dish("Mushroom pappardelle", "$21", "Hand-cut pasta and thyme"), Spacer(1, 8), text("To finish", 15, True, "Times", align=1), *dish("Apple cake", "$9", "Salted caramel"), *dish("Cheese board", "$14", "Three cheeses with honey")], footer="")


def holiday() -> None:
    """Drawn, not photographed, so that no real person or place is in it."""
    out, rng, w, h = start("refuse-photo", refuse=True, tests="A holiday picture of a beach"), random.Random(7), 1600, 1200
    pic = Picture.new("RGB", (w, h))
    d = ImageDraw.Draw(pic)
    for y in range(h):
        t = y / h
        d.line((0, y, w, y), fill=(int(96 + 190 * t), int(168 + 90 * t), 226) if y < 560 else (int(18 + 60 * (t - .46)), int(110 + 120 * (t - .46)), 150) if y < 800 else (226 - int(30 * t), 200 - int(30 * t), 150))
    d.ellipse((1180, 110, 1330, 260), fill=(255, 243, 190))
    for _ in range(420):
        x, y = rng.randrange(w), rng.randrange(566, 795)
        d.line((x, y, x + rng.randrange(20, 90), y), fill=(190, 225, 232), width=2)
    d.polygon([(700, 640), (930, 640), (890, 690), (740, 690)], fill=(120, 60, 40))
    d.polygon([(810, 420), (810, 630), (930, 630)], fill=(250, 250, 245))
    trunk = [(260 + 60 * math.sin(i / 14), 1090 - i * 7) for i in range(100)]
    d.line(trunk, fill=(96, 66, 42), width=34, joint="curve")
    tx, ty = trunk[-1]
    for a in range(0, 360, 40):
        d.line([(tx + r * math.cos(math.radians(a)), ty + r * math.sin(math.radians(a)) + r * r / 900) for r in range(0, 280, 10)], fill=(34, 104 + rng.randrange(30), 52), width=22, joint="curve")
    d.pieslice((980, 780, 1340, 1060), 180, 360, fill=(214, 70, 62))
    d.line((1160, 800, 1160, 1090), fill=(240, 240, 240), width=9)
    d.rectangle((1010, 1040, 1300, 1100), fill=(70, 130, 180))
    pic = Picture.blend(pic.filter(ImageFilter.GaussianBlur(1.6)), Picture.merge("RGB", [grain((w, h), rng)] * 3), 0.07)
    pic.save(out / "IMG_2288.jpg", quality=80)


if __name__ == "__main__":
    work = HERE / ".work"
    work.mkdir(exist_ok=True)
    calloway(work)
    shutil.rmtree(work)
    for make in (tidewater, mercer, halden, brandt, osprey, cape_lantern, stonefield, menu, holiday):
        make()
