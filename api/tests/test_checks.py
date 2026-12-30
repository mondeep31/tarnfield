"""An unchecked value can't meet a rule, and missing documents don't stop the file."""
from datetime import date
from pathlib import Path

import pytest

from readings import BLANK, SAMPLES, bowling, case, dental, millwork, q, restaurants
from tarnfield.compare import open_items
from tarnfield.documents import Document, open_folder
from tarnfield.evidence import amounts, dates, numbers, supports, ticked
from tarnfield.rules import apply_rules, settle
from tarnfield.schedule import read_schedule
from tarnfield.schema import Quoted, ScheduleLayout, Workbook
from tarnfield.verify import check


def ids(c):
    return [i.id for i in open_items(c)]


def results(c):
    return {r.id: r.result for r in apply_rules(c)}


@pytest.mark.parametrize(("line", "answer"), [
    ("Alcohol sold [X] Yes   [ ] No", "yes"), ("Alcohol sold [ ] Yes   [X] No", "no"), ("Alcohol sold Yes [ ] No [x]", "no"), ("Alcohol sold Yes [X] No [ ]", "yes"),
    ("Alcohol sold ☒ Yes ☐ No", "yes"), ("Alcohol sold ( ) Yes (X) No", "no"), ("Alcohol sold _X_ Yes ___ No", "yes"),
    ("Alcohol sold [ ] Yes [ ] No", None), ("Alcohol sold [X] Yes [X] No", None), ("Alcohol sold [X] Yes", None), ("Alcohol sold Yes No", None),
])
def test_which_box_is_ticked(line, answer):
    assert ticked(line) == answer
    assert [supports("sells_alcohol", a, line) for a in ("yes", "no")] == [answer == "yes", answer == "no"]


def test_a_tick_box_read_the_wrong_way_round_is_caught():
    answers = bowling()
    answers["application"].sells_alcohol = q("no", "Alcohol sold or served [X] Yes   [ ] No")
    assert "check_sells_alcohol" in ids(case("TF-20398", answers))


def test_a_clipped_quote_cannot_hide_the_boxes():
    answers = millwork()
    answers["application"].commercial_cooking = q("yes", "Commercial cooking")
    assert "check_commercial_cooking" in ids(case("TF-20414", answers))


@pytest.mark.parametrize("text", ["18-Jun-2025", "06/18/25", "6/18/2025", "June 18, 2025", "18 June 2025", "JUN 18, 2025", "June 18th, 2025", "2025-06-18", "18-JUN-25"])
def test_date_formats(text):
    assert dates(f"Date of loss {text} Closed") == {date(2025, 6, 18)}


def test_numbers_in_words_and_numbered_questions():
    assert 41_500_000 in numbers("around $41.5M in values") and 265_000 in numbers("about 265k")
    assert numbers("11. Number of locations 4") == {4}


def test_an_amount_followed_by_a_comma():
    text = "Target premium $27,000, start date 15 February."
    assert numbers(text) == {27_000, 15} and amounts(text) == {27_000}
    assert numbers("Broken 1,2,3 and 1,000,00") == set()


@pytest.mark.parametrize("quote", ["Dust hazard analysis completed", "Commercial cooking [ ] Yes   [X] No"])
def test_a_yes_the_page_does_not_give_cannot_meet_a_rule(quote):
    answers = millwork()
    answers["application"].dust_hazard_analysis = q("yes", quote)
    c = case("TF-20414", answers)
    met = quote == "Dust hazard analysis completed"  # Clipped, but the printed line behind it has the box ticked
    assert results(c)["P-05"] == ("met" if met else "not met")


def test_a_no_read_as_yes_cannot_avoid_the_decline_quietly():
    answers = restaurants()
    answers["application"].hood_suppression = q("yes", "HOOD SUPPRESSION SYSTEM AT EVERY COOKING LOCATION? No", 2)
    c = case("TF-20409", answers)
    assert "check_hood_suppression" in ids(c) and results(c)["P-08"] == "not met"


def test_restaurants_need_hoods_even_if_the_cooking_answer_was_missed():
    answers = restaurants()
    answers["application"].commercial_cooking = answers["application"].hood_suppression = BLANK
    assert results(case("TF-20409", answers))["P-08"] == "refer"


def test_a_high_alcohol_share_is_referred():
    c = case("TF-20409")
    assert results(c)["G-04"] == "met"
    c.facts["alcohol_receipts_share"].value = 31
    assert results(c)["G-04"] == "refer"


def test_a_value_known_only_from_a_scan_cannot_meet_a_rule():
    answers = dental()
    del answers["schedule"]
    c = case("TF-20421", answers, scans_read_twice=False)
    assert results(c)["P-11"] == "not met" and "values" in ids(c)
    assert settle(c, apply_rules(c)).authority == "Senior underwriter"


def test_missing_documents_do_not_stop_the_file():
    c = case("TF-20418", {})
    assert {"values", "loss_runs", "check_application"} <= set(ids(c))
    assert "met" not in results(c).values()


@pytest.mark.parametrize(("value", "state"), [("Property, General Liability, Liquor Liability", "verified"), ("Property, General Liability, Auto Liability", "unverified"), ("Calder Ridge Indemnity", "unverified")])
def test_an_answer_that_runs_on_to_the_next_line(value, state):
    doc, page = next((d, n) for d in open_folder(SAMPLES / "TF-20409") for n, text in enumerate(d.pages, 1) if "LINES REQUESTED" in text)
    assert check("cover_requested", Quoted(value=value, quote="LINES REQUESTED Property, General Liability, Liquor", page=page), doc).state == state


@pytest.mark.parametrize(("note", "times", "state"), [
    ({"A1": "Values ($000)"}, 1000, "verified"), ({"A1": "All figures in thousands"}, 1000, "verified"), ({"A1": "USD 000s"}, 1000, "verified"), ({"C2": "Building (000)", "D2": "Total (000)"}, 1000, "verified"),
    ({"C2": "Building ($000)"}, 1, "unverified"), ({"A1": "Values over $2,000,000 need a survey"}, 1, "verified"), ({"A1": "Deductible $1,000"}, 1, "verified"),
])
def test_figures_in_thousands(note, times, state):
    cells = {"A1": "Values", "A2": "Where", "B2": "Use", "C2": "Building", "D2": "Total", "A3": "1 Elm St", "B3": "Shop", "C3": 3900, "D3": 3900, "D4": 3900} | note
    layout = ScheduleLayout(sheet="S", address="A", city=None, state=None, occupancy="B", year_built=None, roof_year=None, sprinklered=None, building="C", contents=None, business_income=None, total="D", location_rows=[3], total_row=4, cold_storage_rows=[])
    total = read_schedule(Workbook(tables=[layout]), Document("v.xlsx", Path("v.xlsx"), sheets={"S": cells})).total
    assert (total.value, total.state) == (3900 * times, state)
