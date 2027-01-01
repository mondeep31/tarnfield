"""The shape shared by the pipeline, the API and the web app. web/lib/types.ts mirrors it.

The pipeline returns a `Prepared`. The API stores it, adds what people did, and serves a `Submission`.
"""
from typing import Literal

from pydantic import BaseModel

DocKind = Literal["application", "schedule", "loss_runs", "covering_note", "other"]
Action = Literal["quote", "decline", "refer"]
Status = Literal["preparing", "failed", "assistant", "broker", "ready", "referred", "decided"]


class Source(BaseModel):
    """Where something came from. `file` is a submission file, a policy-system record (SUB-..., POL-...) or a guide section (P-03)."""
    kind: Literal["file", "record", "guide"] = "file"
    file: str
    label: str  # Short and human: "Schedule, K13", "Application, p. 2", "Past submission SUB-24-3381"
    page: int | None = None
    sheet: str | None = None
    cells: list[str] = []  # Spreadsheet cells to highlight
    quote: str = ""  # Exact words to highlight


class Fact(BaseModel):
    id: str
    group: Literal["Insured", "Property", "Liability", "Losses"]
    label: str
    value: str  # Ready to show. "Not given" when missing
    state: Literal["verified", "unverified", "conflict", "missing", "corrected"]
    problem: str = ""  # Why it is unverified
    sources: list[Source]
    headline: str | None = None  # Short value for the figure strip. Exactly five facts have one
    was: str | None = None  # Set by the API when a person corrects it
    by: str | None = None


class Item(BaseModel):
    id: str
    kind: Literal["conflict", "missing", "old", "unverified"]
    title: str  # Under 50 characters
    detail: str
    sources: list[Source]
    ask: str | None  # The question for the broker. None when only Tarnfield can settle it
    status: Literal["open", "asked", "acknowledged"] = "open"
    by: str | None = None


class Finding(BaseModel):
    """Something the agent found by following leads."""
    id: str
    headline: str
    detail: str
    link: Literal["certain", "likely", "possible"]
    rules: list[str]
    sources: list[Source]
    ask: str | None
    quotes_checked: bool  # True means code found every quote. It does not mean the conclusion is right
    problem: str = ""


class Rule(BaseModel):
    id: str
    title: str
    result: Literal["met", "refer", "not met", "decline"]
    because: str
    sources: list[Source]


class Reason(BaseModel):
    short: str  # Under 30 characters
    text: str
    rule: str | None
    sources: list[Source]


class Recommendation(BaseModel):
    action: Action
    summary: str  # "Refer to a senior underwriter"
    because: list[Reason]  # At most three


class ValueBar(BaseModel):
    """One bar of the schedule-against-application chart. Parts are in dollars."""
    label: str
    total: int
    parts: list[int]
    extra_from: int | None = None  # Index of the first part that the other document lacks


class Email(BaseModel):
    to: str
    subject: str
    intro: str
    close: str
    sent_by: str | None = None
    body: str | None = None


class Step(BaseModel):
    at: str  # ISO 8601, UTC
    actor: Literal["Code", "Model", "Agent"]
    text: str
    detail: str
    outcome: Literal["done", "flag", "stop"]


class ModelCall(BaseModel):
    step: str
    model: str
    request_id: str | None
    input_tokens: int
    output_tokens: int


class File(BaseModel):
    name: str
    kind: DocKind


class Prepared(BaseModel):
    """Everything the pipeline produces for one submission."""
    id: str
    insured: str
    business: str
    broker: str
    broker_contact: str
    effective: str  # "1 Feb 2027"
    tiv: int | None  # The higher total when documents disagree
    badge: str | None  # The headline mismatch, such as "Application says $41.0M"
    finding: str  # The most important thing in one plain sentence
    files: list[File]
    facts: list[Fact]
    items: list[Item]
    findings: list[Finding]
    rules: list[Rule]
    recommendation: Recommendation
    authority: str | None  # Lowest role that may quote. Older results can say None, meaning nobody
    bars: list[ValueBar]  # Empty when there is nothing to compare
    email: Email
    steps: list[Step]
    calls: list[ModelCall]
    guide_version: str
    authority_version: str


class Decision(BaseModel):
    action: Action
    by: str
    role: str
    reason: str
    note: str
    to: str | None = None
    at: str
    agreed: bool | None  # Same as the recommendation. None once a referral has been made


class Row(BaseModel):
    """One line of the queue. `insured` and the rest are "" or None until the file has been read."""
    id: str
    insured: str
    business: str
    broker: str
    tiv: int | None
    effective: str
    received: str  # ISO 8601, UTC
    late: bool
    fit: Literal["outside", "complete", ""]  # Outside the guide, or nothing missing. Either can be answered the day it arrives
    status: Status
    next: str
    owner: str


class Run(BaseModel):
    state: Literal["none", "queued", "running", "done", "failed"]  # "none": never prepared, nothing waiting
    steps: list[Step]
    error: str | None = None


class Change(BaseModel):
    """One thing that is different since the broker replied."""
    kind: Literal["recommendation", "authority", "new", "settled", "answer"]
    label: str
    was: str
    now: str
    why: str = ""
    sources: list[Source] = []


class Reply(BaseModel):
    at: str  # ISO 8601, UTC
    files: list[str]
    changes: list[Change]


class Submission(Row):
    prepared: Prepared | None  # With people's corrections and item statuses applied
    decisions: list[Decision]
    run: Run
    files: list[File] = []  # The originals, also when nothing has been prepared
    goes_to: str = ""  # Who gets the file when an assistant passes it on
    reply: Reply | None = None  # The broker's latest reply, once the file has been prepared with it


class RecordEvent(BaseModel):
    seq: int
    at: str  # ISO 8601, UTC
    actor: str
    kind: Literal["Received", "Prepared", "Failed", "Corrected", "Sent", "Handed over", "Acknowledged", "Decided"]
    text: str
    detail: list[tuple[str, str]]
    hash: str
    prev: str
