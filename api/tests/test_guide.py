"""What the appetite guide says about industries, states, building types and size."""
from dataclasses import replace

import pytest

from readings import case
from tarnfield.recommend import recommend
from tarnfield.rules import apply_rules, settle, state_of

CLEAN = "TF-20421"


def changed(**place):
    """A clean file with one thing different at its first location."""
    c = case(CLEAN)
    c.schedule.places[0] = replace(c.schedule.places[0], **place)
    return c


def business(words):
    c = case(CLEAN)
    c.facts["operations"].value = words
    return c


def sized(amount):
    c = case(CLEAN)
    c.value.value = amount
    return c


def judged(c, id):
    rules = apply_rules(c)
    rule, gate = next(r for r in rules if r.id == id), settle(c, rules)
    return rule.result, gate.action, gate.authority


@pytest.mark.parametrize("words, result, action", [
    ("General dentistry", "met", "quote"), ("Warehousing of food", "met", "quote"), ("Scrap metal yard", "decline", "decline"), ("Fireworks distribution", "decline", "decline"),
    ("Falconry displays", "refer", "refer"), ("Machining and finishing", "met", "quote"), ("Coal mining", "decline", "decline")])
def test_industries(words, result, action):
    assert judged(business(words), "E-01")[:2] == (result, action)


def test_a_business_that_is_not_described_is_missing_rather_than_refused():
    assert judged(business(None), "E-01")[:2] == ("not met", "quote")


@pytest.mark.parametrize("address, state", [("1 Main St, Macon GA", "GA"), ("1 Main St, Macon, GA 31201", "GA"), ("1 Main St, Macon, Georgia", "GA"), ("1 Main St, Tampa FL 33601-1234", "FL"), ("1 Main St", None)])
def test_the_state_is_read_from_the_address(address, state):
    assert state_of(address) == state


def test_one_location_in_another_state_is_referred_and_all_of_them_is_a_decline():
    assert judged(changed(address="1 Bay St, Tampa FL"), "E-02")[:2] == ("refer", "refer")
    c = case(CLEAN)
    c.schedule.places[:] = [replace(x, address="1 Bay St, Tampa FL 33601") for x in c.schedule.places]
    assert judged(c, "E-02")[:2] == ("decline", "decline")
    assert recommend(c, settle(c, apply_rules(c)), []).because[0].short == "state outside the guide"


@pytest.mark.parametrize("kind, result", [("JM", "met"), ("Masonry noncombustible", "met"), ("FR", "not met"), ("Wood frame", "refer"), ("Frame", "refer"), ("", "not met"), ("Type 9", "not met")])
def test_building_types(kind, result):
    assert judged(changed(construction=kind), "E-03")[0] == result


@pytest.mark.parametrize("amount, action, role", [
    (10_000_000, "quote", "Underwriter"), (10_000_001, "refer", "Senior underwriter"), (50_000_000, "refer", "Senior underwriter"), (50_000_001, "refer", "Chief Underwriting Officer")])
def test_who_can_quote_follows_the_size(amount, action, role):
    assert judged(sized(amount), "A-1")[1:] == (action, role)


def test_an_exception_is_referred_whatever_its_size():
    c = changed(construction="Wood frame")
    assert c.value.value < 10_000_000 and judged(c, "E-03") == ("refer", "refer", "Senior underwriter")


def test_over_every_other_limit_goes_to_the_chief_underwriting_officer():
    c = sized(56_200_000)
    advice = recommend(c, settle(c, apply_rules(c)), [])
    assert advice.summary == "Refer to the Chief Underwriting Officer" and advice.because[0].text == "$56.2M is over the $50.0M limit for a senior underwriter."
