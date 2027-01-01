"""What people can do to a submission. Each function runs inside a transaction that holds the lock on the submission's row."""
from datetime import UTC, datetime

import psycopg

from tarnfield.wording import a_role
from tarnfield.wording import millions as money

from . import limits, record
from .cases import Case, questions
from .errors import need
from .people import ASSISTANT, COMPLIANCE, User, by_name

EXCEPTION = "Exception to the guide"  # Also in REASONS in web/components/panels.tsx


def _editable(case: Case) -> None:
    need(case.stage != "decided", 409, "A decision is recorded. The file is closed to changes.")
    need(case.status != "preparing", 409, "This file is still being prepared.")
    need(case.status != "failed", 409, "This file could not be prepared. Prepare it again first.")


def _add_event(conn: psycopg.Connection, case: Case, user: User, kind: str, text: str, detail: list[tuple[str, str]] = [], at: datetime | None = None) -> None:
    record.add(conn, case.workspace, case.id, user.name, kind, text, [*detail, *case.labels], at)


def _move(conn: psycopg.Connection, case: Case, stage: str, owner: str) -> None:
    conn.execute("UPDATE submissions SET stage = %s, owner = %s WHERE workspace = %s AND id = %s", (stage, owner, case.workspace, case.id))


def _set_item(conn: psycopg.Connection, case: Case, item: str, status: str, user: User) -> None:
    conn.execute("""INSERT INTO item_statuses (workspace, submission, item, status, by) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (workspace, submission, item) DO UPDATE SET status = excluded.status, by = excluded.by""", (case.workspace, case.id, item, status, user.name))


def correct(conn: psycopg.Connection, case: Case, fact_id: str, value: str, user: User) -> None:
    _editable(case)
    need(user.role != COMPLIANCE, 403, "Compliance can read files but not change them.")
    fact = next((f for f in case.prepared.facts if f.id == fact_id), None)
    need(fact, 404, "We couldn't find this fact. Reload the page and try again.")
    value = value.strip()
    need(value, 400, "Enter a value.")
    if fact_id == limits.VALUE_FACT:
        amount = limits.dollars(value)
        need(amount, 400, "Enter a dollar amount, such as $48,200,000.")
        value = f"${amount:,}"
    conn.execute("INSERT INTO corrections (workspace, submission, fact, was, value, by) VALUES (%s, %s, %s, %s, %s, %s)", (case.workspace, case.id, fact_id, fact.value, value, user.name))
    _add_event(conn, case, user, "Corrected", f"{fact.label} corrected", [("From", fact.value), ("To", value)])


def send_email(conn: psycopg.Connection, case: Case, ids: list[str], body: str, user: User) -> None:
    _editable(case)
    need(user.role == ASSISTANT, 403, "An underwriting assistant sends broker emails.")
    need(not case.prepared.email.sent_by, 409, "This email has already been sent.")
    need(case.stage == "assistant", 409, "This file is already with an underwriter.")
    ids = list(dict.fromkeys(ids))
    need(ids, 400, "Choose at least one item to ask about.")
    need(set(ids) <= set(questions(case.prepared)), 400, "The questions have changed. Reload the page and try again.")
    need(body.strip(), 400, "Write a message to the broker.")
    conn.execute("INSERT INTO emails (workspace, submission, asked_about, body, sent_by) VALUES (%s, %s, %s, %s, %s)", (case.workspace, case.id, ids, body, user.name))
    for item in case.prepared.items:
        if item.id in ids:
            _set_item(conn, case, item.id, "asked", user)
    _move(conn, case, "broker", case.owner)
    _add_event(conn, case, user, "Sent", "Email sent to the broker (demo)", [("To", case.prepared.email.to), ("Message", body)])


def may_add_reply(case: Case, user: User) -> None:
    need(not case.decisions, 409, "A decision or referral is recorded, so nothing can be added to this file.")
    _editable(case)
    need(user.role == ASSISTANT, 403, "An underwriting assistant adds broker replies.")


def mark_ready(conn: psycopg.Connection, case: Case, user: User) -> None:
    _editable(case)
    need(user.role == ASSISTANT, 403, "An underwriting assistant passes files on.")
    need(case.stage in ("assistant", "broker"), 409, "This file is already with an underwriter.")
    to, advice = limits.who_decides(case.prepared), case.prepared.recommendation
    _move(conn, case, "ready", to.name)
    still_open = sum(i.status != "acknowledged" for i in case.prepared.items)
    _add_event(conn, case, user, "Handed over", f"Passed to {to.name} for a decision", [
        *([("Why them", " ".join(r.text for r in advice.because))] if advice.action == "refer" else []), ("Items still open", str(still_open))])


def acknowledge(conn: psycopg.Connection, case: Case, item_id: str, user: User) -> None:
    _editable(case)
    need(user.is_underwriter, 403, "Only an underwriter can accept an open item.")
    _need_owner(case, user)
    _need_authority(case, user)
    item = next((i for i in case.prepared.items if i.id == item_id), None)
    need(item, 404, "We couldn't find this item. Reload the page and try again.")
    if item.status == "acknowledged":
        return
    _set_item(conn, case, item_id, "acknowledged", user)
    _add_event(conn, case, user, "Acknowledged", f"Accepted as open: {item.title}")


def _need_owner(case: Case, user: User) -> None:
    need(case.stage in ("ready", "referred"), 409, "An assistant hasn't passed this file on yet.")
    need(case.owner == user.name, 403, f"This file is with {case.owner}.")


def _need_authority(case: Case, user: User) -> None:
    value, authority = case.prepared.tiv, case.prepared.authority
    need(value is not None, 409, "The total insured value is not known. Add it before quoting.")
    need(user.limit >= value, 403, f"{money(value)} is over your {money(user.limit)} limit. Refer it instead.")
    need(limits.ROLES.index(user.role) >= limits.ROLES.index(authority), 403, f"This file needs {a_role(authority)}. Refer it instead.")


def _may_quote(case: Case, user: User, reason: str) -> None:
    _need_authority(case, user)
    need(all(i.status == "acknowledged" for i in case.prepared.items), 409, "Accept each open item before quoting.")
    need(case.prepared.recommendation.action != "decline" or reason == EXCEPTION, 409, f"The appetite guide says to decline. To quote, give the reason \u201c{EXCEPTION}\u201d.")


def decide(conn: psycopg.Connection, case: Case, action: str, reason: str, note: str, to: str | None, user: User, at: datetime | None = None) -> None:
    _editable(case)
    need(user.is_underwriter, 403, "Only an underwriter can record a decision.")
    _need_owner(case, user)
    need(action in ("quote", "decline", "refer"), 400, "Choose quote, decline or refer.")
    reason, note = reason.strip(), note.strip()
    need(reason, 400, "Choose a reason.")
    need(len(note) >= 10, 400, "Say why, in at least 10 characters.")
    if action == "quote":
        _may_quote(case, user, reason)
    if action == "refer":
        senior = by_name(to)
        need(senior and senior.limit > user.limit, 400, "Refer to someone with higher authority.")
    else:
        to = None
    recommended = case.prepared.recommendation
    # Once the file has reached someone senior enough, the advice to refer it has been followed, so later decisions are not compared with it.
    followed = any(d.action == "refer" for d in case.decisions) or recommended.action == "refer" and action != "refer" and limits.ROLES.index(user.role) >= limits.ROLES.index(case.prepared.authority)
    agreed = None if followed else action == recommended.action
    at = at or datetime.now(UTC)
    conn.execute("INSERT INTO decisions (workspace, submission, action, by, role, reason, note, referred_to, agreed, at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                 (case.workspace, case.id, action, user.name, user.role, reason, note, to, agreed, at))
    _move(conn, case, "referred" if action == "refer" else "decided", to or case.owner)
    text = {"quote": "Decided to quote", "decline": "Declined", "refer": f"Referred to {to}"}[action]
    _add_event(conn, case, user, "Decided", text, [
        ("Reason", reason), ("In their words", note), ("Authority", f"{user.role}, {user.may_quote}"), 
        ("Insured value used", money(case.prepared.tiv) if case.prepared.tiv is not None else "Not known"),
        ("Recommendation shown", recommended.summary), *(("Reason shown", r.text) for r in recommended.because), *(("Finding shown", f.headline) for f in case.prepared.findings),
        ("Same as recommendation", "Not compared. The advice was to refer it, and it was" if agreed is None else "Yes" if agreed else "No"),
        ("Open items at the time", "; ".join(f"{i.title} ({'accepted' if i.status == 'acknowledged' else i.status})" for i in case.prepared.items) or "None")], at)
