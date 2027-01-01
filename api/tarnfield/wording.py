"""How values are written for people."""
import re
from datetime import date


def dollars(amount: int) -> str:
    return f"${amount:,}"


def millions(amount: int) -> str:
    tenths = (amount + 50_000) // 100_000  # Whole numbers, because floating point turns 38.05 into 38.0
    return f"${tenths // 10}.{tenths % 10}M" if amount >= 1_000_000 else dollars(amount)


def day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def show(value: object) -> str:
    match value:
        case None:
            return "Not given"
        case date():
            return day(value)
        case int():
            return f"{value:,}"
    return str(value)


def count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}" if names else ""


def town(address: str) -> str:
    """"88 Shop Rd, Columbia SC" becomes "Columbia"."""
    without_state = re.sub(r",?\s+[A-Z]{2}(\s+\d{5}(-\d{4})?)?\s*$", "", address)
    return without_state.rsplit(",", 1)[-1].strip() or address


def towns(addresses: list[str]) -> str:
    """Names a few places, or counts them when there are many."""
    names = list(dict.fromkeys(town(a) for a in addresses))
    return join(names) if len(names) == len(addresses) and len(names) <= 3 else count(len(addresses), "location")


def plain_name(name: object) -> str:
    """A company name without punctuation or the kind of company."""
    kinds = {"inc", "llc", "co", "corp", "ltd", "company", "corporation", "incorporated", "limited", "l", "c", "the"}
    return " ".join(w for w in re.findall(r"[a-z0-9]+", str(name).lower().replace("&", " and ")) if w not in kinds)


def sentence(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:]


def lower_first(text: str) -> str:
    """For a description used mid-sentence. Leaves initials such as "HVAC" alone."""
    return text if text[1:2].isupper() else text[:1].lower() + text[1:]


def a_role(role: str) -> str:
    """"a senior underwriter", but "the Chief Underwriting Officer": there is only one."""
    if role.startswith("Chief"):
        return f"the {role}"
    return f"{'an' if role[0] in 'AEIOU' else 'a'} {role.lower()}"
