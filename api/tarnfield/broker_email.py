"""The draft email to the broker. A person edits it and sends it; nothing here can."""
import re

from .case import Case
from .contract import Email, Finding, Item
from .wording import show

SIGNED = "Ines Varga\nTarnfield Commercial Insurance"


def draft(case: Case, items: list[Item], findings: list[Finding]) -> Email:
    contact, firm = case.facts["broker_contact"].value, case.facts["broker_firm"].value
    insured = re.sub(r",? (Inc|LLC|Co|Corp)\.?$", "", show(case.facts["named_insured"].value)) if case.facts["named_insured"].value else "this submission"
    asking = any(x.ask for x in (*items, *findings))
    thanks = f"Thanks for your reply on {insured}." if case.replies else f"Thanks for sending {insured}."
    hello = f"Hi {str(contact).split()[0]}," if contact else "Hello,"
    intro = "To give you an answer, we need the following:" if asking else "We have what we need for now."
    close = "Once we have these, an underwriter can look at it." if asking else "We'll be in touch once an underwriter has looked at it."
    return Email(to=", ".join(str(x) for x in (contact, firm) if x) or "Broker", subject=f"{insured}: what we still need" if asking else f"{insured}: received",
                 intro=f"{hello}\n\n{thanks} {intro}", close=f"{close}\n\nThanks,\n{SIGNED}")
