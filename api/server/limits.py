"""Who may quote a file, given what the pipeline found and what people have corrected since.

A correction can raise the authority needed and never lower it. Otherwise someone could type a smaller value and quote
a file that is over their limit, with no document behind the new figure.
"""
import re

from tarnfield.contract import Prepared
from tarnfield.rules import ROLES, SENIOR, role_for

from .people import UNDERWRITER, USERS, User

VALUE_FACT = "schedule_total"

# Facts that a referral or decline rule reads. The rules ran on the old answer, so after a correction a senior has to look.
RULE_FACTS = frozenset({
    "operations", "occupancy", "sprinklers", "ammonia_refrigeration", "process_safety_plan", "commercial_cooking", "hood_suppression",
    "combustible_dust", "dust_hazard_analysis", "alcohol_receipts_share", "largest_loss",
})


def dollars(text: str) -> int | None:
    """Reads "$48,200,000", "48200000" or "$48.2M"."""
    found = re.fullmatch(r"\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(m|million)?", text.strip(), re.IGNORECASE)
    if not found or len(text) > 30:
        return None
    amount = float(found[1].replace(",", "") + (found[2] or ""))
    return round(amount * 1_000_000 if found[3] else amount) or None


def value_to_use(prepared: Prepared, corrected: str | None) -> int | None:
    known = [v for v in (prepared.tiv, dollars(corrected) if corrected else None) if v is not None]
    return max(known, default=None)


def authority_needed(prepared: Prepared, value: int | None, changed: set[str]) -> str:
    """The lowest role that may quote."""
    needed = [prepared.authority or SENIOR, role_for(value or 0)] + ([SENIOR] if changed & RULE_FACTS else [])
    return max(needed, key=ROLES.index)


def who_decides(prepared: Prepared) -> User:
    """The first person who could quote it, so nobody gets a file only to send it up. Any underwriter can decline, so a file the guide turns down starts with the first."""
    role = UNDERWRITER if prepared.recommendation.action == "decline" else prepared.authority or SENIOR
    return next(u for u in USERS.values() if u.role == role)
