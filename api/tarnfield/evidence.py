"""Decides whether printed words support a value. No model runs here."""
import re
from datetime import date, datetime

from .documents import CELL, Document, squash, windows

SCAN = "This page is a scan and nothing else has read it"
SCAN_DIFFERS = "A second reading of this scan doesn't show it"
ENOUGH_WORDS = 0.6  # Share of a quote's words that OCR must find on one line, since it often misreads a letter
ENOUGH_DIGITS = 5  # A number this long is unlikely to be on the page by chance

DATE_FORMATS = [
    (r"(?<!\d)\d{1,2}/\d{1,2}/\d{4}", "%m/%d/%Y"), (r"(?<![\d/])\d{1,2}/\d{1,2}/\d{2}(?![\d/])", "%m/%d/%y"),
    (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"), (r"\d{4}/\d{2}/\d{2}", "%Y/%m/%d"),
    (r"(?<!\d)\d{1,2}-[a-z]{3}-\d{4}", "%d-%b-%Y"), (r"(?<!\d)\d{1,2}-[a-z]{3}-\d{2}(?!\d)", "%d-%b-%y"),
    (r"(?<!\d)\d{1,2} [a-z]{3} \d{4}", "%d %b %Y"), (r"(?<!\d)\d{1,2} [a-z]+ \d{4}", "%d %B %Y"),
    (r"\b[a-z]{3} \d{1,2},? \d{4}", "%b %d %Y"), (r"\b[a-z]+ \d{1,2},? \d{4}", "%B %d %Y"),
    # A month alone counts as its first day.
    (r"(?<![\d/])\d{1,2}/\d{4}", "%m/%Y"), (r"(?<!\d )\b[a-z]{3} \d{4}", "%b %Y"), (r"(?<!\d )\b[a-z]+ \d{4}", "%B %Y"),
]
NUMBERING = r"^\s*\d{1,2}[.)]\s+"
LETS_A_RULE_PASS = {"hood_suppression", "dust_hazard_analysis"}  # A wrong "yes" here would hide a problem, so the quote has to say it
DONE = r"\b(y|yes|installed|serviced|completed|done|dated|in place|on file|attached)\b"


def numbers(text: str) -> set[int]:
    text = re.sub(r"(?<=\d) ?, ?(?=\d{3}(?!\d))", ",", CELL.sub(" ", text))
    text = re.sub(NUMBERING, "", text)  # "11. Number of locations 4" does not say 11.
    found = {int(n.replace(",", "")) for n in re.findall(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?![\d,])|(?<![\d.,])\d+(?![\d,])", text)}
    for amount, unit in re.findall(r"(?<![\d.,])(\d+(?:\.\d+)?)\s?(m|mm|million|k|thousand)\b", text, re.I):
        found.add(round(float(amount) * (1_000 if unit.lower() in ("k", "thousand") else 1_000_000)))
    return found


def amounts(text: str) -> set[int]:
    """Numbers printed as money, which leaves out claim numbers and years."""
    return {int(n.replace(",", "")) for n in re.findall(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,])", text)} | {int(n) for n in re.findall(r"\$\s?(\d+)(?![\d,])", text)}


def dates(text: str) -> set[date]:
    text = re.sub(r"(?<=\d) ?/ ?(?=\d)", "/", squash(text))
    text = re.sub(r"(?<=\d)(st|nd|rd|th)\b|(?<=[a-z]{3})\.(?= \d)", "", text, flags=re.I)
    found = set()
    for pattern, form in DATE_FORMATS:
        for hit in re.findall(pattern, text, re.I):
            try:
                found.add(datetime.strptime(hit.replace(",", ""), form).date())
            except ValueError:
                pass
    return found


def ticked(line: str) -> str | None:
    """Which of two boxes is ticked, "yes" or "no". None when that isn't certain."""
    line = re.sub(r"[\u2611\u2612\u2713\u2714\u2717\u2718\u25a0]|[(\[]\s*[x\u2713\u2714]\s*[)\]]|_+x_+", " [x] ", line, flags=re.I)
    line = re.sub(r"[\u2610\u25a1]|[(\[]\s*[)\]]|_{2,}", " [ ] ", line)
    marks = [("box", m[1].strip() == "x") if m[1] is not None else ("word", m[2].lower()) for m in re.finditer(r"\[([x ])\]|\b(yes|no)\b", line, re.I)]
    first = next((i for i, m in enumerate(marks) if m[0] == "box"), None)
    if first is None or len(marks) != 4 or [m[0] for m in marks[:2]] == ["word", "word"]:
        return None
    pairs = [dict(marks[:2]), dict(marks[2:])]
    if any(len(p) != 2 for p in pairs) or marks[0][0] != marks[2][0] or {p["word"] for p in pairs} != {"yes", "no"}:
        return None
    chosen = [p["word"] for p in pairs if p["box"]]
    return chosen[0] if len(chosen) == 1 else None


def has_boxes(line: str) -> bool:
    return bool(re.search(r"[\u2610-\u2612\u25a0\u25a1\u2713\u2714\u2717\u2718]|[(\[]\s*x?\s*[)\]]|_{2,}", line, re.I))


def supports(id: str, answer: str, line: str) -> bool:
    """Does this printed line give this answer? False when it gives the other one, or leaves the box blank."""
    words = re.sub(r"\(\s*Y(es)?\s*/\s*N(o)?\b[^)]*\)|\bY(es)?\s*/\s*N(o)?\b", " ", line, flags=re.I).strip()
    if has_boxes(words):
        return ticked(words) == answer
    says_yes, says_no = bool(re.search(r"\b(y|yes)\b", words, re.I)), bool(re.search(r"\b(n|no|none|not)\b", words, re.I))
    if words.endswith(("?", ":")) or (says_yes and says_no):  # With both printed and no box to be seen, nobody can say which was meant.
        return False
    if answer == "no":
        return says_no
    return not says_no and (id not in LETS_A_RULE_PASS or bool(re.search(DONE, words, re.I)))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{2,}", text.lower()))


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def on_scan(quote: str, readings: list[str]) -> str | None:
    """The line OCR read where the model saw this quote, or None. A letter may differ. A digit may not."""
    wanted, digits = _words(quote), _digits(quote)
    if not wanted:  # Only a number was quoted, so there is no label to find it by.
        return next((squash(t) for t in readings if len(digits) >= ENOUGH_DIGITS and digits in re.sub(r"[\s,]", "", t)), None)
    for text in readings:
        lines = windows(text, 1)
        shares = [len(wanted & _words(line)) / len(wanted) for line in lines]
        if not shares or max(shares) < ENOUGH_WORDS:
            continue
        n = shares.index(max(shares))
        if digits in _digits(lines[n]):
            return lines[n]
        # The answer may be printed under its label. A label line with other digits is a different answer, not a missing one.
        if not _digits(re.sub(NUMBERING, "", lines[n])) and digits in _digits(" ".join(lines[n:n + 2])):
            return " ".join(lines[n:n + 2])
    return None


def find(quote: str | None, page: int, doc: Document) -> tuple[str, str]:
    """The printed words behind a quote, and what is wrong when they can't be found."""
    if page in doc.scans:
        readings = doc.second_readings.get(page)
        if not readings:
            return "", SCAN
        line = on_scan(quote or "", readings)
        return (line, "") if line else ("", SCAN_DIFFERS)
    if not quote or not doc.says(quote, page):
        return "", "These words are not on that page"
    return quote, ""


def same_text(value: str, printed: str, scanned: bool) -> bool:
    if scanned:
        value, printed = (re.sub(r"[^a-z0-9]", "", t.lower()) for t in (value, printed))
    return bool(value) and squash(value).lower() in squash(printed).lower()
