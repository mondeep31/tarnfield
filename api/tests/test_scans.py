"""A scanned value counts only when a second reading, made without the model, shows the same thing."""
import asyncio
from datetime import date

import pytest

from readings import FILES, SCANNED, readings
from tarnfield.case import assemble
from tarnfield.compare import open_items
from tarnfield.evidence import SCAN, SCAN_DIFFERS
from tarnfield.ocr import read_scans
from tarnfield.steps import StepLog


def dental_with(second_reading):
    found, log = readings("TF-20421"), StepLog()
    asyncio.run(read_scans([r.doc for r in found], second_reading, log))
    return assemble("TF-20421", date(2026, 12, 30), found), log


def test_a_second_reading_that_agrees_verifies_the_value():
    c, _ = dental_with(lambda path, page: [SCANNED])
    assert c.facts["effective_date"].state == c.facts["total_insured_value"].state == "verified"
    assert open_items(c) == []


@pytest.mark.parametrize("page", [
    SCANNED.replace("310,000", "810,000"),  # One digit differs
    SCANNED.replace("310,000", "810,000") + "\nPrior value 6,310,000",  # The right number, on another line
    SCANNED.replace("$6, 310,000", "") + "\nx\ny\n6,310,000",  # The right number, away from its label
])
def test_a_different_digit_is_never_verified(page):
    c, _ = dental_with(lambda path, _: [page])
    assert (c.facts["total_insured_value"].state, c.facts["total_insured_value"].problem) == ("unverified", SCAN_DIFFERS)
    assert open_items(c)[0].title == "1 scanned value to check"


def test_a_value_printed_under_its_label_is_found():
    c, _ = dental_with(lambda path, page: ["Proposed effective date\n3/1/2027\nTotal insured value\n$6,310,000"])
    assert c.facts["total_insured_value"].state == "verified"


def test_without_a_second_reader_the_values_wait_for_a_person():
    c, log = dental_with(None)
    assert c.facts["effective_date"].problem == SCAN
    assert [i.id for i in open_items(c)] == ["scan"] and open_items(c)[0].title == "2 scanned values to check"
    assert log.steps[0].outcome == "flag"


def test_a_reader_that_fails_does_not_stop_the_file():
    def broken(path, page):
        raise RuntimeError("timeout")

    c, log = dental_with(broken)
    assert c.facts["effective_date"].state == "unverified" and log.steps[0].outcome == "flag"


def test_files_without_scans_are_not_read_twice():
    assert all(not r.doc.scans for id in FILES if id != "TF-20421" for r in readings(id))
