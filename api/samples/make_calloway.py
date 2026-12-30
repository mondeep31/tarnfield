"""Writes the broker files for TF-20418. All people, companies and figures are invented.

Run: uv run python samples/make_calloway.py
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

OUT = Path(__file__).parent / "TF-20418"

LOCATIONS = [
    (1, "2210 Harbor Point Rd, Savannah GA", "Cold storage", "MNC", 1998, None, "Y", 8_400_000, 3_100_000, 1_500_000),
    (2, "415 Industrial Blvd, Macon GA", "Cold storage", "MNC", 2004, 2019, "Y", 5_200_000, 1_900_000, 800_000),
    (3, "88 Shop Rd, Columbia SC", "Cold storage", "JM", 1994, None, "Y", 4_750_000, 1_650_000, 700_000),
    (4, "1200 Donaldson Rd, Greenville SC", "Dry whse", "MNC", 2011, 2011, "Y", 3_900_000, 1_400_000, 600_000),
    (5, "6020 Rozzelles Ferry Rd, Charlotte NC", "Cold storage", "MNC", 2008, 2021, "Y", 4_600_000, 1_750_000, 750_000),
    (6, "3301 Amnicola Hwy, Chattanooga TN", "Dry whse", "NC", 2015, 2015, "Y", 2_900_000, 950_000, 350_000),
    (7, "1744 Doug Barnard Pkwy, Augusta GA", "Truck terminal", "NC", 2016, 2016, "N", 2_050_000, 700_000, 250_000),
]


def schedule() -> None:
    """A lived-in spreadsheet: a stale subtotal, two rows added under it, two blank roof years."""
    wb = Workbook()
    ws = wb.active
    ws.title = "SOV 2027"
    ws["A1"], ws["A2"] = "CALLOWAY COLD STORAGE: STATEMENT OF VALUES 2027", "Updated by R. Calloway, added new sites"
    ws.append([])
    heads = ["Loc", "Address", "Occupancy", "Const", "Yr blt", "Roof", "Spk", "Building", "Contents", "BI", "Total"]
    for i, h in enumerate(heads, 1):
        ws.cell(4, i, h).font = Font(bold=True)
    for row, loc in zip([5, 6, 7, 8, 9, 11, 12], LOCATIONS):
        for i, v in enumerate((*loc, sum(loc[7:])), 1):
            ws.cell(row, i, v)
    ws["K10"] = sum(sum(x[7:]) for x in LOCATIONS[:5])
    ws["A13"], ws["K13"] = "TOTAL", sum(sum(x[7:]) for x in LOCATIONS)
    for row in ws.iter_rows(min_row=5, min_col=8, max_col=11):
        for c in row:
            c.number_format = "#,##0"
    ws.column_dimensions["B"].width = 40
    wb.save(OUT / "Calloway SOV 2027 v3 FINAL.xlsx")


def form(c: Canvas, y: float, rows: list[tuple[str, str]]) -> float:
    for label, value in rows:
        c.setFont("Helvetica", 7.5); c.drawString(54, y, label)
        c.setFont("Courier", 10); c.drawString(250, y, value)
        c.setLineWidth(0.4); c.line(54, y - 7, 558, y - 7)
        y -= 25
    return y


def application() -> None:
    c = Canvas(str(OUT / "scan_0142.pdf"), pagesize=letter, invariant=1)

    def head(title: str, page: int) -> None:
        c.setFont("Helvetica-Bold", 13); c.drawString(54, 740, title)
        c.setFont("Helvetica", 7.5); c.drawString(54, 726, "Commercial property and general liability"); c.drawRightString(558, 740, f"Page {page} of 2")

    head("COMMERCIAL INSURANCE APPLICATION", 1)
    form(c, 690, [
        ("PRODUCER", "Lattimer & Rowe"), ("PRODUCER CONTACT", "Dev Lattimer"), ("DATE", "12/29/2026"),
        ("LINES REQUESTED", "Property, General Liability"), ("CURRENT CARRIER", "Pellworth Mutual"), ("REASON FOR MARKETING", "Renewal terms"),
        ("BILLING", "Agency bill"), ("NEW OR RENEWAL", "New to this company"),
    ])
    c.showPage()
    head("APPLICANT AND PREMISES INFORMATION", 2)
    form(c, 690, [
        ("NAMED INSURED", "Calloway Cold Storage, Inc."), ("FEIN", "00-4418207"), ("PROPOSED EFFECTIVE DATE", "02/01/2027"),
        ("DESCRIPTION OF OPERATIONS", "Refrigerated and dry warehousing"), ("", "for food distributors"),
        ("YEARS IN BUSINESS", "31"), ("NUMBER OF LOCATIONS", "5"), ("TOTAL INSURED VALUE", "$41,000,000"),
        ("REFRIGERANT USED", "Ammonia (anhydrous)"), ("PROCESS SAFETY MANAGEMENT PLAN? (Y/N, ATTACH)", ""),
        ("ANY OPEN CLAIMS?", "See loss runs"), ("SIGNED", "R. Calloway"),
    ])
    c.save()


def loss_runs() -> None:
    c = Canvas(str(OUT / "LossRun_CCS_5yr.pdf"), pagesize=letter, invariant=1)
    c.setFont("Helvetica-Bold", 12); c.drawString(54, 740, "PELLWORTH MUTUAL    LOSS RUN REPORT")
    c.setFont("Helvetica", 9); c.drawString(54, 722, "Insured: Calloway Cold Storage Inc"); c.drawString(54, 708, "Valued as of: 09/14/2026"); c.drawString(300, 708, "Policy term: 02/01 to 02/01")
    x = [54, 100, 165, 385, 445, 505]
    y = 676.0

    def row(cells: list[str], bold: bool = False) -> None:
        nonlocal y
        c.setFont("Courier-Bold" if bold else "Courier", 7.6)
        for pos, cell in zip(x, cells):
            c.drawString(pos, y, cell)
        y -= 17

    row(["YEAR", "DOL", "DESCRIPTION", "PAID", "RESERVED", "STATUS"], True)
    for r in [
        ["2022", "07/11/2022", "Forklift damage to racking, Columbia", "18,400", "0", "Closed"],
        ["2023", "02/02/2023", "Water damage, burst pipe, Charlotte", "41,750", "0", "Closed"],
        ["2023", "10/19/2023", "Third-party injury, loading dock, Macon", "22,500", "0", "Closed"],
        ["2024", "03/08/2024", "Ammonia release, stock spoilage, Macon", "287,000", "125,000", "OPEN"],
        ["2025", "", "No losses reported", "0", "0", ""],
        ["2026", "04/30/2026", "Hail, roof units, Greenville", "22,900", "0", "Closed"],
    ]:
        row(r)
    row(["", "", "TOTAL", "392,550", "125,000", ""], True)
    y -= 16
    row(["TERM", "PREMIUM"], True)
    for yr, p in [("2022", "188,000"), ("2023", "196,000"), ("2024", "211,000"), ("2025", "229,000"), ("2026", "242,000")]:
        row([yr, p])
    c.save()


def note() -> None:
    (OUT / "email.txt").write_text(
        "From: Dev Lattimer, Lattimer & Rowe\nTo: Submissions, Tarnfield Commercial Insurance\n"
        "Date: 30 Dec 2026 09:11\nSubject: Calloway Cold Storage - prop + GL eff 2/1\n\n"
        "Hi team,\n\nNew one for you. Calloway is a family run cold storage outfit in the Southeast, 31 years in business, "
        "great management. App, SOV and 5 yr loss runs attached.\n\n"
        "Clean account really, one freak loss in 2024 that's all been dealt with. No open claims.\n\n"
        "They're looking to be around $265,000 all in. Pellworth is renewing at 290 so there's room. "
        "It's out with a couple of other markets, so a quick answer would help.\n\nThanks,\nDev\n")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    schedule(); application(); loss_runs(); note()
