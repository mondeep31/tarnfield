"""Opens and converts one submission's files. Started by receive.py with limits; never imported by the API.

Run: python -m intake.child FOLDER [--reply]
Reads FOLDER/in/1, 2, 3... and FOLDER/names.json. Writes FOLDER/out/ and FOLDER/result.json.
"""
import json
import re
import resource
import sys
from contextlib import suppress
from hashlib import sha256
from pathlib import Path

from . import limits, mail, pdf, pictures, sheets, words
from .kinds import kind_of, read_text
from .names import clean, unused
from .problems import DAMAGED, TOO_MUCH, Problem

NO_INSURANCE = "We couldn't find an insurance document here. Send an application, a schedule of values, loss runs or a broker's note."
INSURANCE_WORDS = re.compile(r"insur|polic(?:y|ies)|premium|coverage|underwrit|loss run|claim|broker|applicant|deductible|schedule of values|statement of values|occupancy|sprinkler|liability|carrier|submission|renewal|\bfein\b|\btiv\b|\bsov\b", re.I)


class Submission:
    def __init__(self, folder: Path):
        self.inbox, self.out = folder / "in", folder / "out"
        self.out.mkdir()
        self.taken: set[str] = set()
        self.kept: list[dict] = []
        self.pages = 0
        self.unread = False  # A scan. Its words aren't known yet, so it can't be called irrelevant.
        self.words: set[str] = set()

    DONE = {
        "pdf": "PDF copied page by page. Scripts, links and attached files were left out.",
        "xlsx": "Excel file copied as values. Formulas, links and comments were left out.",
        "xls": "Old Excel file turned into .xlsx, values only.",
        "csv": "CSV file turned into .xlsx.",
        "docx": "Word file turned into text. Pictures in it were not read.",
        "txt": "Text file copied.",
        "eml": "Email turned into text.",
        "msg": "Outlook message turned into text.",
    }

    def add(self, path: Path, name: str, depth: int = 0, inside: str = "") -> None:
        kind = kind_of(path, name)
        if kind in ("eml", "msg"):
            self._add_mail(path, name, kind, depth, inside)
            return
        suffix = {"xlsx": ".xlsx", "xls": ".xlsx", "csv": ".xlsx", "docx": ".txt", "txt": ".txt"}.get(kind, ".pdf")
        target = self._target(name, suffix)
        match kind:
            case "pdf":
                self._count_pages(pdf.rebuild(path, target))
                texts = pdf.text_of(target)
                self.unread |= any(len(t.strip()) < 50 for t in texts)
                self._look_for_insurance(" ".join(texts))
            case "xlsx":
                self._look_for_insurance(sheets.from_xlsx(path, target))
            case "xls":
                self._look_for_insurance(sheets.from_xls(path, target))
            case "csv":
                self._look_for_insurance(sheets.from_csv(path, target))
            case "docx":
                self._write_text(target, words.to_text(path))
            case "txt":
                self._write_text(target, read_text(path))
            case _:
                self._count_pages(pictures.to_pdf(path, kind, target))
                self.unread = True
        self._keep(path, name, target, inside, self.DONE.get(kind, "Picture turned into a PDF."))

    def _add_mail(self, path: Path, name: str, kind: str, depth: int, inside: str) -> None:
        if depth > 1:
            raise Problem("This email holds an email that holds another. Send the inner one separately.")
        message = mail.open_eml(path) if kind == "eml" else mail.open_msg(path)
        target = self._target(name, ".txt")
        self._write_text(target, message.text)
        left_out = f" Not used: {', '.join(clean(n) for n in message.left_out)}." if message.left_out else ""
        self._keep(path, name, target, inside, self.DONE[kind] + left_out)
        for number, (attached, data) in enumerate(message.attachments, 1):
            attached = clean(attached)
            unpacked = self.inbox / f"{path.name}-{number}"
            unpacked.write_bytes(data)
            try:
                if len(data) > limits.MAX_FILE_BYTES:
                    raise Problem(f"This file is over {limits.MAX_FILE_BYTES // limits.MB} MB.")
                self.add(unpacked, attached, depth + 1, name)
            except Problem as problem:
                raise Problem(f"Its attachment \"{attached}\" was refused. {problem}") from problem

    def _target(self, name: str, suffix: str) -> Path:
        if len(self.taken) >= limits.MAX_OUTPUT_FILES:
            raise Problem(f"With attachments, this submission has more than {limits.MAX_OUTPUT_FILES} files.")
        return self.out / unused(name, suffix, self.taken)

    def _keep(self, path: Path, name: str, target: Path, inside: str, done: str) -> None:
        self.kept.append({"name": name, "inside": inside, "saved_as": target.name, "sha256": sha256(path.read_bytes()).hexdigest(), "done": done})

    def _write_text(self, target: Path, text: str) -> None:
        if len(text) > limits.MAX_TEXT:
            raise Problem(f"This text is too long. Send up to {limits.MAX_TEXT:,} characters.")
        target.write_text(text, encoding="utf-8")
        self._look_for_insurance(text)

    def _count_pages(self, pages: int) -> None:
        self.pages += pages
        if self.pages > limits.MAX_PAGES:
            raise Problem(pdf.TOO_MANY_PAGES)

    def _look_for_insurance(self, text: str) -> None:
        self.words |= {w.lower() for w in INSURANCE_WORDS.findall(text)}

    @property
    def is_insurance(self) -> bool:
        """A cheap first look that needs no model: two different words from the trade, anywhere in the submission."""
        return self.unread or len(self.words) >= 2


def _limit_this_process() -> None:
    for what, amount in ((resource.RLIMIT_CPU, limits.CHILD_SECONDS), (resource.RLIMIT_FSIZE, limits.CHILD_OUTPUT),
                         (resource.RLIMIT_NOFILE, 128), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, limits.CHILD_MEMORY)):
        with suppress(ValueError, OSError):  # macOS has no working memory limit. Linux, where this is deployed, does.
            resource.setrlimit(what, (amount, amount))


def main() -> None:
    _limit_this_process()
    folder = Path(sys.argv[1])
    submission, problems = Submission(folder), []
    unexpected: list[str] = []
    names = json.loads((folder / "names.json").read_text())
    for number, name in enumerate(names, 1):
        try:
            submission.add(folder / "in" / str(number), name)
        except Problem as problem:
            problems.append({"name": name, "problem": str(problem)})
        except (MemoryError, RecursionError):
            problems.append({"name": name, "problem": TOO_MUCH})
        except Exception as error:  # Readers can fail in ways nobody listed. One odd file shouldn't hide what's wrong with the others.
            problems.append({"name": name, "problem": DAMAGED})
            unexpected.append(type(error).__name__)
    # "The roof is from 2019" is a fair reply about a submission we already know is insurance.
    if not problems and "--reply" not in sys.argv and not submission.is_insurance:
        problems = [{"name": name, "problem": NO_INSURANCE} for name in names]
    (folder / "result.json").write_text(json.dumps({"kept": submission.kept, "problems": problems, "unexpected": unexpected}))


if __name__ == "__main__":
    main()
