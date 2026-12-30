"""Files that are not laid out like the samples."""
from datetime import date

import pytest
from openpyxl import Workbook as Book
from reportlab.pdfgen.canvas import Canvas

from readings import BLANK, calloway, case, losses, q, table
from tarnfield.case import Reading, assemble
from tarnfield.compare import open_items
from tarnfield.documents import open_document
from tarnfield.schema import PrintedSchedule, ScheduleRow, Workbook

ROWS = ["12 Mill Rd, Dalton GA Warehouse 1999 2015 Yes 1,000,000 500,000 1,500,000", "9 Elm St, Rome GA Office 2010 2010 No 700,000 300,000 1,000,000"]


def text(tmp_path, name, *lines):
    (tmp_path / name).write_text("\n".join(lines))
    return open_document(tmp_path / name)


def sheet(tmp_path, name, **sheets):
    book = Book()
    book.remove(book.active)
    for title, rows in sheets.items():
        ws = book.create_sheet(title)
        for row in rows:
            ws.append(row)
    book.save(tmp_path / name)
    return open_document(tmp_path / name)


def printed_row(line, total):
    street, rest = line.split(" GA ")
    use, built, roof, sprinklers, building, contents, _ = rest.split()
    return ScheduleRow(address=f"{street} GA", occupancy=use, year_built=int(built), roof_year=int(roof), sprinklers=sprinklers, amounts=[int(building.replace(",", "")), int(contents.replace(",", ""))], total=total, cold_storage=False, quote=line, page=1)


def printed(total="2500000", quote="Grand total 2,500,000", rows=(1_500_000, 1_000_000)):
    return PrintedSchedule(rows=[printed_row(line, t) for line, t in zip(ROWS, rows)], total=q(total, quote))


def only(*found):
    return assemble("T", date(2026, 12, 30), list(found))


def checks(c):
    return {i.id: i.detail for i in open_items(c) if i.id.startswith("check_")}


def test_a_schedule_in_a_text_table(tmp_path):
    doc = text(tmp_path, "values.txt", *ROWS, "Grand total 2,500,000")
    c = only(Reading("schedule", doc, printed()))
    assert (c.facts["schedule_total"].value, c.facts["schedule_total"].state) == (2_500_000, "verified")
    assert [x.sprinklered for x in c.places] == [True, False]


def test_a_misread_or_dropped_row_in_a_text_table_is_caught(tmp_path):
    doc = text(tmp_path, "values.txt", *ROWS, "Grand total 2,500,000")
    misread = printed()
    misread.rows[0].amounts = [1_000_000, 800_000]
    dropped = printed()
    dropped.rows.pop()
    for answer in (misread, dropped, printed(total=None, quote=None)):
        assert only(Reading("schedule", doc, answer)).facts["schedule_total"].state == "unverified"


def test_locations_on_two_sheets_are_added_together(tmp_path):
    head = ["Address", "Use", "Built", "Roof", "Spk", "Bldg", "Cont", "BI", "Total"]
    doc = sheet(tmp_path, "v.xlsx", GA=[head, ["1 Oak St, Rome GA", "Office", 2010, 2010, "Y", 5, 5, 0, 10], ["Total", *[None] * 7, 10]], SC=[head, ["2 Pine St, Aiken SC", "Office", 2012, 2012, "Y", "$7", "3", 0, "$10"], ["Total", *[None] * 7, 10]])
    tables = [table(name, "A B C D E F G H I", [2], 3).tables[0] for name in ("GA", "SC")]
    c = only(Reading("schedule", doc, Workbook(tables=tables)))
    assert (c.facts["schedule_total"].value, c.facts["schedule_total"].state) == (20, "verified")
    assert "2 Pine St" in only(Reading("schedule", doc, Workbook(tables=tables[:1]))).facts["schedule_total"].problem


def test_figures_in_thousands_are_multiplied(tmp_path):
    doc = sheet(tmp_path, "v.xlsx", S=[["Values ($000s)"], ["1 Oak St, Rome GA", "Office", 2010, 2010, "Y", 5, 5, 0, 10], ["Total", *[None] * 7, 10]])
    total = only(Reading("schedule", doc, table("S", "A B C D E F G H I", [2], 3))).facts["schedule_total"]
    assert (total.value, total.state) == (10_000, "verified")


def test_two_schedules_are_not_chosen_between_quietly(tmp_path):
    old = text(tmp_path, "old values.txt", *ROWS, "Grand total 2,500,000")
    c = case("TF-20418", extra=[Reading("schedule", old, printed())])
    item = next(i for i in open_items(c) if i.id == "check_schedule_total")
    assert "old values.txt" in item.detail and "Calloway SOV" in item.detail and item.ask
    assert c.facts["schedule_total"].value == 48_200_000


def test_two_applications_that_disagree(tmp_path):
    other = calloway()["application"].model_copy(deep=True)
    for name in type(other).model_fields:
        if name != "business":
            setattr(other, name, BLANK)
    other.fein, other.location_count = q("00-9999999", "Tax ID 00-9999999"), q("5", "Locations 5")
    c = case("TF-20418", extra=[Reading("application", text(tmp_path, "app2.txt", "Tax ID 00-9999999", "Locations 5"), other)])
    assert "app2.txt says 00-9999999" in checks(c)["check_fein"] and "check_location_count" not in checks(c)


def loss_run(tmp_path, name, day, amount, year, extra=0):
    shown = day.strftime("%m/%d/%Y")
    lines = ["Insured: Calloway Cold Storage, Inc.", "Valued 12/01/2026", f"{shown} Fire {amount:,} 0 Closed", f"Total {amount + extra:,} 0", f"{year} 50,000"]
    answer = losses(q("Calloway Cold Storage, Inc.", lines[0]), q("2026-12-01", lines[1]), [(day.isoformat(), "Fire", amount, 0, lines[2])], [lines[4]])
    return Reading("loss_runs", text(tmp_path, name, *lines), answer)


def test_loss_runs_from_two_insurers_are_combined(tmp_path):
    c = case("TF-20418", extra=[loss_run(tmp_path, "older.txt", date(2021, 5, 4), 30_000, 2021)])
    assert (c.facts["incurred"].value, c.facts["incurred"].state) == (547_550, "verified")
    assert c.facts["valued"].value == date(2026, 9, 14)  # The older of the two dates


def test_the_same_loss_in_two_editions_is_counted_once(tmp_path):
    same = only(loss_run(tmp_path, "a.txt", date(2024, 1, 2), 9_000, 2024), loss_run(tmp_path, "b.txt", date(2024, 1, 2), 9_000, 2024))
    assert (same.facts["incurred"].value, same.facts["incurred"].state) == (9_000, "verified")
    grown = only(loss_run(tmp_path, "a.txt", date(2024, 1, 2), 9_000, 2024), loss_run(tmp_path, "b.txt", date(2024, 1, 2), 12_000, 2024))
    assert (grown.facts["incurred"].value, grown.facts["incurred"].state) == (12_000, "unverified")


@pytest.mark.parametrize(("words", "state"), [("No losses reported in five years", "verified"), ("Loss history", "unverified")])
def test_an_empty_loss_run_has_to_say_it_is_empty(tmp_path, words, state):
    answer = losses(BLANK, BLANK, [], [])
    assert only(Reading("loss_runs", text(tmp_path, "l.txt", words), answer)).facts["incurred"].state == state


def test_a_loss_run_in_a_spreadsheet(tmp_path):
    doc = sheet(tmp_path, "l.xlsx", Losses=[["Date", "What", "Paid", "Reserve", "Status"], [date(2024, 1, 2), "Fire", 9000, 0, "Closed"], ["Total", None, 9000, 0]])
    quote = doc.pages[0].splitlines()[1]
    c = only(Reading("loss_runs", doc, losses(BLANK, BLANK, [("2024-01-02", "Fire", 9000, 0, quote)], [])))
    assert c.facts["incurred"].state == "verified" and c.lines[0].fact.sources[0].cells == ["A2", "B2", "C2", "D2", "E2"]


def test_answers_typed_into_a_pdf_form_can_be_read(tmp_path):
    canvas = Canvas(str(tmp_path / "form.pdf"))
    canvas.drawString(50, 700, "Named insured and the other details of the applicant")
    canvas.acroForm.textfield(name="insured", value="Acme Widgets", x=50, y=650, width=200, height=20)
    canvas.save()
    assert open_document(tmp_path / "form.pdf").says("Acme Widgets", 1)
