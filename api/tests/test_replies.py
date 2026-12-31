"""What a broker's later reply does to a file."""
import json
import shutil
from datetime import date
from pathlib import Path

from readings import BLANK, SAMPLES, bowling, case, losses, q, readings
from tarnfield.case import Reading, assemble
from tarnfield.changes import changes, in_words
from tarnfield.compare import open_items
from tarnfield.contract import File
from tarnfield.documents import open_document
from tarnfield.present import present
from tarnfield.rules import apply_rules, settle
from tarnfield.schema import BrokerReply

REPLIES = Path(__file__).parents[2] / "web" / "public" / "examples" / "replies"
DAY = date(2026, 12, 31)


def came_later(path, kind, answer):
    doc = open_document(path)
    doc.kind, doc.arrived, doc.title = kind, DAY, "Reply"
    return Reading(kind, doc, answer)


def reply(path, **given):
    return came_later(path, "covering_note", BrokerReply(**{n: given.get(n, BLANK) for n in BrokerReply.model_fields}))


def result(c, files=()):
    return present(c, settle(c, apply_rules(c)), open_items(c), [], [File(name=f, kind="other") for f in files], [], [])


def quillan_losses(path=REPLIES / "TF-20406" / "Quillan loss runs 5yr.pdf"):
    return came_later(path, "loss_runs", losses(q("Quillan Auto Parts", "Insured: Quillan Auto Parts"), q("2026-12-28", "Losses valued as of December 28, 2026"), [
        ("2023-03-14", "Water damage to stock, Knoxville", 12650, 0, "03/14/2023 Water damage to stock, Knoxville Closed 12,650 0 12,650"),
        ("2025-09-22", "Racking collapse, main warehouse", 96400, 190600, "09/22/2025 Racking collapse, main warehouse Open 96,400 190,600 287,000"),
    ], ["2022 71,200", "2023 73,900", "2024 76,400", "2025 79,800", "2026 83,100"]))


def test_a_missing_document_settles_the_item_and_can_change_the_recommendation():
    sent = quillan_losses()
    before, after = result(case("TF-20406")), result(case("TF-20406", extra=[sent]))
    assert (before.recommendation.action, after.recommendation.action, after.items) == ("quote", "refer", [])
    found = changes(before, after, {sent.doc.name})
    assert [in_words(c) for c in found] == [
        "Recommendation: Quote once the open items are settled \u2192 Refer to a senior underwriter", "Can quote: Underwriter \u2192 Senior underwriter", "Settled: No loss runs",
        "Incurred losses: Not given \u2192 $299,650", "Loss ratio, 5 years: Not given \u2192 78.0% on $384,400 premium",
        "Largest loss: Not given \u2192 $287,000, racking collapse, main warehouse, 22 Sep 2025, open", "Loss runs valued: Not given \u2192 28 Dec 2026"]
    assert all(s.file == sent.doc.name for c in found if c.kind == "answer" for s in c.sources)


def test_an_answer_in_the_email_fills_a_gap():
    sent = reply(REPLIES / "TF-20398" / "RE Northgate Lanes.txt", alcohol_receipts_share=q("38", "Alcohol was 38% of total receipts last year"))
    before, after = result(case("TF-20398")), result(case("TF-20398", extra=[sent]))
    assert after.recommendation.action == "refer" and after.items == []
    assert "Alcohol share of receipts: Not given \u2192 38%" in [in_words(c) for c in changes(before, after, {sent.doc.name})]


def test_an_answer_that_contradicts_the_application_goes_to_a_person(tmp_path):
    path = tmp_path / "reply.txt"
    path.write_text("The hood suppression system is not installed at Dalton.")
    c = case("TF-20398", extra=[reply(path, hood_suppression=q("no", "The hood suppression system is not installed at Dalton."))])
    assert c.facts["hood_suppression"].state == "unverified" and "disagree" in c.facts["hood_suppression"].problem
    assert "check_hood_suppression" in [i.id for i in open_items(c)]


def test_loss_runs_are_judged_by_the_day_they_came():
    sent = quillan_losses()
    sent.answer.valued = q("2026-12-31", "Losses valued as of December 28, 2026")
    c = case("TF-20406", extra=[sent])
    c.facts["valued"].value, c.facts["valued"].state = DAY, "verified"  # After the submission, but not after the reply
    assert next(r for r in apply_rules(c) if r.id == "L-04").result == "met"


def newer(valued, premiums, tmp_path, lines=None):
    old = bowling()["loss_runs"]
    kept = old.losses if lines is None else lines
    text = "\n".join(["Insured Northgate Lanes", f"Valuation date {valued}", *(x.quote for x in kept), f"Total $0 ${sum(x.paid for x in kept):,}", *(p.quote for p in premiums)])
    path = tmp_path / "newer.txt"
    path.write_text(text)
    answer = old.model_copy(update={"valued": q(valued, f"Valuation date {valued}"), "losses": kept, "premiums": premiums})
    return came_later(path, "loss_runs", answer)


def test_newer_loss_runs_replace_the_old_ones_only_when_nothing_is_missing(tmp_path):
    old = bowling()["loss_runs"]
    whole = case("TF-20398", extra=[newer("2026-12-30", old.premiums, tmp_path)])
    assert whole.facts["valued"].value == date(2026, 12, 30) and whole.facts["incurred"].value == 74_300
    fewer_years = case("TF-20398", extra=[newer("2026-12-30", old.premiums[1:], tmp_path)])
    assert fewer_years.facts["valued"].value == date(2026, 12, 3)
    lost_a_claim = case("TF-20398", extra=[newer("2026-12-30", old.premiums, tmp_path, old.losses[:2])])
    assert lost_a_claim.facts["incurred"].value == 74_300 and len(lost_a_claim.lines) == 3


def test_nothing_changes_without_a_reply():
    same = result(case("TF-20398"))
    assert changes(same, same, set()) == []


def test_the_pipeline_knows_which_files_came_later(tmp_path):
    from test_prepare import StandIn
    import asyncio
    from tarnfield.prepare import prepare

    folder = tmp_path / "TF-20398"
    shutil.copytree(SAMPLES / "TF-20398", folder)
    name = "RE Northgate Lanes.txt"
    shutil.copy(REPLIES / "TF-20398" / name, folder)
    meta = json.loads((folder / "submission.json").read_text())
    (folder / "submission.json").write_text(json.dumps({**meta, "replies": [{"received": "2026-12-31", "files": [name]}]}))

    class WithReply(StandIn):
        async def parse(self, output_format, messages, **more):
            if output_format is BrokerReply:
                answer = reply(folder / name, alcohol_receipts_share=q("38", "Alcohol was 38% of total receipts last year")).answer
                self.reading["reply"] = answer
            if "<file name" in str(messages) and name not in self.kinds:
                self.kinds = {**self.kinds, name: "covering_note"}
            out = await super().parse(output_format, messages, **more)
            if out.parsed_output is not None and hasattr(out.parsed_output, "files") and name not in [f.file for f in out.parsed_output.files]:
                out.parsed_output.files.append(type(out.parsed_output.files[0])(file=name, kind="covering_note", also=[]))
            return out

    done = asyncio.run(prepare(folder, WithReply("TF-20398"), second_reader=lambda: None))
    share = next(f for f in done.facts if f.id == "alcohol_receipts_share")
    assert (share.value, share.state, share.sources[0].label) == ("38%", "verified", "Broker's reply")
    assert "Read the broker's reply" in [s.text for s in done.steps]
    assert done.recommendation.action == "refer" and done.broker == "Bayline Risk"
    assert "Thanks for your reply on Northgate Lanes." in done.email.intro


def test_the_first_email_still_names_the_broker(tmp_path):
    path = tmp_path / "A reply.txt"
    path.write_text("It is 12%. Sofia")
    sent = reply(path, broker_contact=q("Sofia", "Sofia"))
    c = assemble("TF-20398", date(2026, 12, 29), [sent, *readings("TF-20398")])
    assert c.facts["broker_contact"].value == "Sofia Marchetti"
