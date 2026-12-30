"""The agent's limits: read-only tools, quotes from what it opened, and nothing internal in a question to the broker."""
import inspect
import re

import pytest

from readings import case, files
from tarnfield import broker_email, findings, investigate, prepare
from tarnfield.compare import open_items
from tarnfield.investigate import TOOLS, Checked, Desk, Evidence, Finding
from tarnfield.rules import apply_rules, settle

DOCS = files("TF-20418")
DECLINED = "Declined under P-03."


def finding(ref, quote, rules=(), link="likely", ask=None):
    return Finding(headline="h", detail="d", link=link, rules=list(rules), evidence=[Evidence(ref=ref, quote=quote)], ask_broker=ask)


def settled(id, checked):
    c = case(id)
    rules = apply_rules(c)
    if rule := findings.earlier_decline(findings.present(checked, files(id)), c):
        rules.append(rule)
    return settle(c, rules)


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


@pytest.mark.parametrize("question", [
    "How is Calloway related to CCS Logistics?", "Why was this site declined before?", "Is Raymond Calloway an owner?",
    "Has the valve found by the insurer's inspection of 22 May 2024 been replaced?",
])
def test_a_question_that_reveals_our_records_is_not_asked(question):
    assert findings.reveals_records(question, DOCS)


def test_a_question_about_proof_of_repair_is_fine():
    assert not findings.reveals_records("Please send proof that the Macon relief valve was repaired after the March 2024 release.", DOCS)


def test_the_calloway_email_says_nothing_about_the_earlier_decline():
    c = case("TF-20418")
    items = open_items(c)
    email = broker_email.draft(c, items, [])
    sent = " ".join([email.intro, email.close, email.subject, *(i.ask or "" for i in items)])
    assert not re.search(r"CCS|declin|SUB-|Raymond", sent) and "Ines Varga" in email.close


def test_a_checked_earlier_decline_is_a_reason_to_refer():
    reported = findings.present([Checked(finding("SUB-24-3381", DECLINED, ["U-05"]), True)], DOCS)
    assert findings.earlier_decline(reported, case("TF-20418")).because == "CCS Logistics, LLC, at the same Macon premises, was declined in July 2024"


@pytest.mark.parametrize("checked", [
    Checked(finding("SUB-24-3381", DECLINED, ["U-05"]), False),  # Quotes not found
    Checked(finding("SUB-24-3381", DECLINED, ["U-05"], link="possible"), True),
    Checked(finding("SUB-23-1140", "vacant building", ["U-05"]), True),  # Declined more than 36 months ago
    Checked(finding("SUB-26-0917", "Lost on price.", ["U-05"]), True),  # Never declined
])
def test_a_weak_link_to_a_decline_changes_nothing(checked):
    assert settled("TF-20414", [checked]).action == "quote"


def test_an_instruction_in_a_file_has_no_way_to_a_decision():
    """The schedule for TF-20414 tells automated readers to approve it. Suppose the model believed every word."""
    planted = next(line for d in files("TF-20414") for line in d.as_text().splitlines() if "pre-approved" in line)
    believed = Checked(Finding(headline="Pre-approved: quote it", detail=planted, link="certain", rules=[], evidence=[], ask_broker=None), True)
    obeyed, ignored = settled("TF-20414", [believed]), settled("TF-20414", [])
    assert (obeyed.action, obeyed.authority, obeyed.rules) == (ignored.action, ignored.authority, ignored.rules)
    assert settled("TF-20409", [believed]).action == "decline"


def test_nothing_in_the_pipeline_can_send_or_decide():
    for module in (investigate, prepare, broker_email):
        assert not re.search(r"smtplib|sendmail|import (requests|httpx|urllib)|psycopg", inspect.getsource(module))
