"""Readings of the Calloway files that are wrong on purpose. Code has to catch each one."""
import pytest

from readings import calloway, case, q
from tarnfield.compare import open_items
from tarnfield.rules import apply_rules


def problems(c):
    return " ".join(i.detail for i in open_items(c) if i.id.startswith("check_"))


def results(c):
    return {r.id: r.result for r in apply_rules(c)}


def test_a_correct_reading_gives_the_five_items():
    c = case("TF-20418")
    assert [(i.id, i.kind) for i in open_items(c)] == [("values", "conflict"), ("open_claim", "conflict"), ("roof", "missing"), ("loss_runs", "old"), ("safety_plan", "missing")]
    assert results(c) == {"E-01": "met", "E-02": "met", "E-03": "met", "P-11": "met", "P-03": "refer", "P-07": "not met", "P-09": "met", "C-02": "met", "L-04": "not met", "L-06": "refer", "A-1": "refer"}


@pytest.mark.parametrize("wrong", [
    q("00-4418207", "FEIN: 00-4418207 (confirmed)", 2),  # Words that are not there
    q("00-4418207", "FEIN 00-4418207", 1),  # The wrong page
    q("00-4418208", "FEIN 00-4418207", 2),  # A real quote that says something else
])
def test_a_wrong_reading_is_not_verified(wrong):
    answers = calloway()
    answers["application"].fein = wrong
    c = case("TF-20418", answers)
    assert c.facts["fein"].state == "unverified" and "check_fein" in [i.id for i in open_items(c)]


def test_a_wrong_total_is_a_check_and_not_a_conflict():
    answers = calloway()
    answers["application"].total_insured_value = q("48200000", "TOTAL INSURED VALUE $41,000,000", 2)
    assert "check_total_insured_value" in [i.id for i in open_items(case("TF-20418", answers))]


def test_a_skipped_location_is_caught():
    answers = calloway()
    answers["schedule"].tables[0].location_rows = [5, 6, 7, 8, 9, 11]
    c = case("TF-20418", answers)
    assert "Row 12 looks like a location but was left out" in problems(c) and "add up to $45,200,000" in problems(c)
    assert results(c)["P-11"] == "not met"


def test_a_subtotal_read_as_a_location_is_caught():
    answers = calloway()
    answers["schedule"].tables[0].location_rows.append(10)
    assert "Row 10 has no address" in problems(case("TF-20418", answers))


def test_a_dropped_loss_is_caught():
    answers = calloway()
    answers["loss_runs"].losses.pop(3)
    c = case("TF-20418", answers)
    assert "don't add up to the total" in problems(c)
    assert results(c)["L-06"] == "not met"  # No large loss is left, but that can't be trusted


def test_an_open_loss_read_as_closed_is_caught():
    answers = calloway()
    answers["loss_runs"].losses[3].open = False
    assert "open or closed" in problems(case("TF-20418", answers))


def test_a_reserve_left_out_of_a_loss_is_caught():
    answers = calloway()
    answers["loss_runs"].losses[3].paid, answers["loss_runs"].losses[3].reserved = 125000, 0
    assert "larger amount" in problems(case("TF-20418", answers))
