"""Every sample, from a correct reading to the finished file, compared with its answer key."""
import json

import pytest

from readings import FILES, SAMPLES, case, files
from tarnfield import findings
from tarnfield.compare import open_items
from tarnfield.present import present
from tarnfield.rules import apply_rules, settle


def prepared(id, answers=None):
    c = case(id, answers)
    return present(c, settle(c, apply_rules(c)), open_items(c), findings.present([], files(id)), [], [], [])


@pytest.mark.parametrize("id", FILES)
def test_a_correct_reading_gives_the_expected_file(id):
    key, p = json.loads((SAMPLES / id / "expected.json").read_text()), prepared(id)
    assert sorted(i.id for i in p.items) == sorted(key["items"])
    assert (p.recommendation.action, p.authority) == (key["action"], key["authority"])
    assert p.tiv == key["facts"]["schedule_total"]


@pytest.mark.parametrize("id", FILES)
def test_the_shape_the_web_app_relies_on(id):
    p = prepared(id)
    assert sum(f.headline is not None for f in p.facts) == 5
    assert all(len(i.title) < 50 for i in p.items)
    assert 1 <= len(p.recommendation.because) <= 3
    assert all(len(r.short) < 30 for r in p.recommendation.because)
    assert len({f.id for f in p.facts}) == len(p.facts)
    assert p.finding.endswith(".")


def test_the_main_finding_is_the_missing_locations():
    p = prepared("TF-20418")
    assert p.finding == "Two locations worth $7.2M are on the schedule but not on the application."
    assert [(b.total, b.extra_from) for b in p.bars] == [(48_200_000, 5), (41_000_000, None)]


def test_a_decline_gives_its_reason_first():
    p = prepared("TF-20409")
    assert p.authority == "Senior underwriter" and p.recommendation.because[0].rule == "P-08"


def test_the_other_broker_is_found_by_tax_id_and_not_named_to_this_one():
    item = next(i for i in prepared("TF-20411").items if i.id == "duplicate")
    assert "SUB-26-2093" in [s.file for s in item.sources]
    assert "Kestrel" in item.detail and "Kestrel" not in item.ask


def test_without_loss_runs_no_loss_figure_is_shown():
    p = prepared("TF-20406")
    assert {f.value for f in p.facts if f.group == "Losses"} == {"Not given"}
    assert {r.id: r.result for r in p.rules}["L-06"] == "not met"


def test_questions_that_do_not_apply_are_left_out():
    assert not {"P-03", "P-05", "P-08", "G-04"} & {r.id for r in prepared("TF-20402").rules}


def test_a_city_and_state_in_their_own_columns_are_part_of_the_address():
    p = prepared("TF-20402")
    assert "Savannah" in next(r.because for r in p.rules if r.id == "C-02")
    assert next(i.title for i in p.items if i.id == "roof") == "Roof year: Anderson"


def test_amounts_in_millions_are_rounded_up_at_the_half():
    assert next(f.headline for f in prepared("TF-20402").facts if f.id == "schedule_total") == "$38.1M"
