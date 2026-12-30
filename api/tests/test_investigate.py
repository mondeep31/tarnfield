"""The agent's limits: read-only tools, and quotes that must come from something it opened."""
from pathlib import Path

import pytest

from tarnfield.documents import open_folder
from tarnfield.investigate import TOOLS, Desk, Evidence, Finding

DOCS = open_folder(Path(__file__).parent.parent / "samples" / "TF-20418")


def finding(ref, quote, rules=()):
    return Finding(headline="h", detail="d", link="likely", rules=list(rules), evidence=[Evidence(ref=ref, quote=quote)], ask_broker=None)


def test_there_are_only_read_tools():
    assert all(name.startswith(("search_", "open_")) for name in TOOLS)
    with pytest.raises(ValueError):
        Desk(DOCS).run("record_decision", {"action": "quote"})


def test_a_record_must_be_opened_before_it_is_cited():
    desk = Desk(DOCS)
    assert "SUB-24-3381" in desk.run("search_records", {"query": "415 Industrial Blvd"})
    claim = finding("SUB-24-3381", "found a corroded relief valve")
    assert not desk.check(claim).verified
    desk.run("open_record", {"id": "SUB-24-3381"})
    assert desk.check(claim).verified


def test_a_made_up_quote_or_rule_is_unverified():
    desk = Desk(DOCS)
    desk.run("open_guide_section", {"id": "U-05"})
    assert not desk.check(finding("U-05", "always decline")).verified
    assert not desk.check(finding("U-05", "refer", ["Z-99"])).verified


def test_the_earlier_decline_has_another_name_and_tax_id():
    desk = Desk(DOCS)
    assert "SUB-24-3381" not in desk.run("search_records", {"query": "00-4418207"})
    assert "Calloway Cold Storage" not in desk.run("open_record", {"id": "SUB-24-3381"})
