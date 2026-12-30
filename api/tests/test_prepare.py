"""The whole run with a stand-in for the model."""
import asyncio
from types import SimpleNamespace

import pytest

from readings import FILES, SAMPLES
from tarnfield.contract import Prepared
from tarnfield.investigate import Findings
from tarnfield.prepare import prepare, save
from tarnfield.read import TASKS, ReadError
from tarnfield.schema import SortedFile, Sorting


class StandIn:
    """Answers as the model would: sorts, reads, looks up one thing, then reports nothing."""

    def __init__(self, id, kinds=None):
        self.kinds, self.reading, self.looked = kinds or FILES[id][0], FILES[id][1](), False
        self.beta = SimpleNamespace(messages=self)

    async def parse(self, output_format, messages, **_):
        stop, content, answer = "end_turn", [], None
        if output_format is Sorting:
            names = [d.name for d in SAMPLES.glob("*/*") if f'<file name="{d.name}">' in str(messages)]
            answer = Sorting(files=[SortedFile(file=f, kind=self.kinds.get(f, "other"), also=[]) for f in sorted(set(names))])
        elif output_format is Findings and not self.looked:
            self.looked, stop = True, "tool_use"
            content = [SimpleNamespace(type="tool_use", id="t1", name="search_records", input={"query": "415 Industrial Blvd"})]
        elif output_format is Findings:
            answer = Findings(findings=[])
        else:
            answer = self.reading[next(k for k, (shape, _) in TASKS.items() if shape is output_format)]
        usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        return SimpleNamespace(stop_reason=stop, parsed_output=answer, content=content, usage=usage, model="stand-in", _request_id="r")


def run(id, **more):
    seen = []

    async def on_step(step):
        seen.append(step)

    return asyncio.run(prepare(SAMPLES / id, StandIn(id, **more), on_step, second_reader=lambda: None)), seen


def test_steps_are_passed_on_live_and_in_plain_words():
    result, seen = run("TF-20418")
    assert seen == result.steps
    assert "Searched past submissions for 415 Industrial Blvd" in [s.text for s in seen]
    assert [s.outcome for s in seen][-2:] == ["stop", "stop"]


def test_a_file_without_loss_runs_is_still_prepared():
    result, _ = run("TF-20406")
    assert [i.id for i in result.items] == ["loss_runs"]


def test_other_files_are_listed_and_not_read():
    result, seen = run("TF-20414")
    assert {f.name: f.kind for f in result.files}["DHA report May 2025.pdf"] == "other"
    assert not any("DHA" in s.detail for s in seen if s.actor == "Model")


def test_files_with_no_insurance_document_are_refused_clearly():
    with pytest.raises(ReadError, match="None of these files is an application"):
        run("TF-20418", kinds={"none": "other"})


def test_the_saved_file_reads_back(tmp_path):
    result, _ = run("TF-20418")
    save(result, tmp_path / "x.json")
    assert Prepared.model_validate_json((tmp_path / "x.json").read_text()) == result
