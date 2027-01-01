"""The five people in the demo. The same list is in web/lib/users.ts."""
from dataclasses import dataclass

from tarnfield.guide import AUTHORITY, NO_LIMIT
from tarnfield.wording import millions

ASSISTANT, COMPLIANCE = "Underwriting assistant", "Compliance"
UNDERWRITER, SENIOR, CHIEF = (role for role, _ in AUTHORITY)
LIMITS = dict(AUTHORITY)


@dataclass(frozen=True)
class User:
    id: str
    name: str
    role: str
    limit: int

    @property
    def is_underwriter(self) -> bool:
        return self.limit > 0

    @property
    def may_quote(self) -> str:
        return "any amount" if self.limit >= NO_LIMIT else f"up to {millions(self.limit)}"


USERS = {u.id: u for u in (
    User("ines", "Ines Varga", ASSISTANT, 0),
    User("marcus", "Marcus Oyelaran", UNDERWRITER, LIMITS[UNDERWRITER]),
    User("helen", "Helen Strand", SENIOR, LIMITS[SENIOR]),
    User("renata", "Renata Falk", CHIEF, LIMITS[CHIEF]),
    User("tomasz", "Tomasz Reid", COMPLIANCE, 0),
)}


def by_name(name: str | None) -> User | None:
    return next((u for u in USERS.values() if u.name == name), None)
