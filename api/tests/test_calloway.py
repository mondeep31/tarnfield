"""Checks the code around the model with a hand-written reading, then with readings that are wrong on purpose."""
from datetime import date
from pathlib import Path

import pytest

from tarnfield.documents import open_folder
from tarnfield.prepare import assemble
from tarnfield.schema import Application, CoveringNote, Loss, LossRuns, Quoted, ScheduleLayout, YearPremium

DOCS = {d.name: d for d in open_folder(Path(__file__).parent.parent / "samples" / "TF-20418")}
BY_KIND = {"application": DOCS["scan_0142.pdf"], "schedule": DOCS["Calloway SOV 2027 v3 FINAL.xlsx"], "loss_runs": DOCS["LossRun_CCS_5yr.pdf"], "covering_note": DOCS["email.txt"]}


def q(value, quote, page=1):
    return Quoted(value=value, quote=quote, page=page)


@pytest.fixture
def reading():
    losses = [("2022-07-11", "Forklift damage to racking, Columbia", 18400, 0), ("2023-02-02", "Water damage, burst pipe, Charlotte", 41750, 0), ("2023-10-19", "Third-party injury, loading dock, Macon", 22500, 0),
              ("2024-03-08", "Ammonia release, stock spoilage, Macon", 287000, 125000), ("2026-04-30", "Hail, roof units, Greenville", 22900, 0)]
    return {
        "application": Application(
            named_insured=q("Calloway Cold Storage, Inc.", "NAMED INSURED Calloway Cold Storage, Inc.", 2), fein=q("00-4418207", "FEIN 00-4418207", 2),
            operations=q("Refrigerated and dry warehousing for food distributors", "Refrigerated and dry warehousing", 2), effective_date=q("2027-02-01", "PROPOSED EFFECTIVE DATE 02/01/2027", 2),
            location_count=q("5", "NUMBER OF LOCATIONS 5", 2), total_insured_value=q("41000000", "TOTAL INSURED VALUE $41,000,000", 2),
            ammonia_refrigeration=q("Ammonia", "REFRIGERANT USED Ammonia (anhydrous)", 2), process_safety_plan=q(None, "PROCESS SAFETY MANAGEMENT PLAN? (Y/N, ATTACH)", 2)),
        "schedule": ScheduleLayout(sheet="SOV 2027", address="B", occupancy="C", year_built="E", roof_year="F", sprinklered="G", building="H", contents="I", business_income="J", total="K",
                                   location_rows=[5, 6, 7, 8, 9, 11, 12], total_row=13, cold_storage_rows=[5, 6, 7, 9]),
        "loss_runs": LossRuns(
            insured=q("Calloway Cold Storage Inc", "Insured: Calloway Cold Storage Inc"), valued=q("2026-09-14", "Valued as of: 09/14/2026"),
            losses=[Loss(date=d, description=t, paid=p, reserved=r, open=r > 0, page=1, quote=f"{d[:4]} {d[5:7]}/{d[8:]}/{d[:4]} {t} {p:,} {r:,} {'OPEN' if r else 'Closed'}") for d, t, p, r in losses],
            premiums=[YearPremium(year=y, premium=p, quote=f"{y} {p:,}", page=1) for y, p in [(2022, 188000), (2023, 196000), (2024, 211000), (2025, 229000), (2026, 242000)]]),
        "covering_note": CoveringNote(broker_contact=q("Dev Lattimer", "From: Dev Lattimer, Lattimer & Rowe"), broker_firm=q("Lattimer & Rowe", "From: Dev Lattimer, Lattimer & Rowe"),
                                      target_premium=q("265000", "around $265,000 all in"), says_no_open_claims=q("yes", "No open claims.")),
    }


def run(reading):
    return assemble("TF-20418", date(2026, 12, 30), BY_KIND, reading)


def test_a_correct_reading_gives_the_five_items(reading):
    r = run(reading)
    assert [(i.id, i.kind) for i in r.items] == [("values", "conflict"), ("open_claim", "conflict"), ("roof", "missing"), ("loss_runs", "old"), ("safety_plan", "missing")]
    assert r.facts["schedule_total"].value == 48_200_000 and len(r.locations) == 7
    assert round(r.loss_ratio * 100, 1) == 48.6
    assert "107 days" in r.items[3].title
    assert all(f.state == "verified" for f in r.facts.values() if f.id != "process_safety_plan")


def test_a_made_up_quote_is_not_verified(reading):
    reading["application"].fein = q("00-4418207", "FEIN: 00-4418207 (confirmed)", 2)
    assert run(reading).facts["fein"].state == "unverified"


def test_a_real_quote_with_the_wrong_value_is_not_verified(reading):
    reading["application"].total_insured_value = q("48200000", "TOTAL INSURED VALUE $41,000,000", 2)
    r = run(reading)
    assert r.facts["total_insured_value"].state == "unverified"
    assert "check_total_insured_value" in [i.id for i in r.items]


def test_the_wrong_page_is_not_verified(reading):
    reading["application"].fein = q("00-4418207", "FEIN 00-4418207", 1)
    assert run(reading).facts["fein"].state == "unverified"


def test_a_skipped_location_is_caught(reading):
    reading["schedule"].location_rows = [5, 6, 7, 8, 9, 11]
    titles = " ".join(i.title for i in run(reading).items)
    assert "Row 12 looks like a location but was left out" in titles and "add up to 45,200,000" in titles


def test_a_subtotal_read_as_a_location_is_caught(reading):
    reading["schedule"].location_rows = [5, 6, 7, 8, 9, 10, 11, 12]
    assert "Row 10 has no address" in [i.title for i in run(reading).items]


def test_a_dropped_loss_is_caught(reading):
    reading["loss_runs"].losses.pop(0)
    assert "The losses do not add up to the printed total" in [i.title for i in run(reading).items]


def test_an_open_loss_read_as_closed_is_caught(reading):
    reading["loss_runs"].losses[3].open = False
    assert any("open or closed status" in i.title for i in run(reading).items)


def test_the_rules_send_it_to_a_senior_underwriter(reading):
    g = run(reading).gate
    assert (g.action, g.authority) == ("refer", "Senior underwriter")
    assert {r.id: r.result for r in g.rules} == {"P-11": "met", "P-03": "refer", "P-07": "not met", "P-09": "met", "C-02": "met", "L-04": "not met", "L-06": "refer", "A-1": "refer"}
