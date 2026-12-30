"""Decides what a file is from its content. The name is only a hint between plain text, CSV and email."""
import re
import zipfile
from pathlib import Path

import olefile

from . import limits
from .problems import DAMAGED, EXPANDS, MACROS, PASSWORD, UNKNOWN, Problem

PICTURES = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg", b"II*\0": "tif", b"MM\0*": "tif"}
HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1"}
EMAIL_ONLY_HEADERS = re.compile(r"^(received|message-id|mime-version|return-path|dkim-signature|content-type):", re.I | re.M)
ANY_HEADERS = re.compile(r"\A(?:[A-Za-z][\w-]*:.*(?:\r?\n[ \t].*)*\r?\n)+")


# Within a group a wrong name is an honest mistake: phones call HEIC photos .jpg, and exports call CSV files .txt.
GROUPS = {"PDF": {"pdf"}, "spreadsheet": {"xlsx", "xls", "xlsm", "xlsb", "csv", "tsv"}, "Word file": {"docx", "doc", "docm"},
          "picture": {"png", "jpg", "jpeg", "tif", "tiff", "heic", "heif"}, "email": {"eml", "msg"}, "text file": {"txt", "csv", "tsv", "eml"},
          "program or web page": {"exe", "com", "bat", "cmd", "scr", "dll", "msi", "js", "vbs", "ps1", "sh", "jar", "app", "html", "htm", "svg", "xml", "zip", "rar", "7z"}}


def kind_of(path: Path, name: str) -> str:
    """The content decides. A name that claims something else is refused, because one of the two is wrong."""
    kind = _kind_from_content(path, name)
    suffix = name.rpartition(".")[2].lower() if "." in name else ""
    claimed = [group for group, members in GROUPS.items() if suffix in members]
    if claimed and not any(kind in GROUPS[group] for group in claimed):
        actual = next(group for group, members in GROUPS.items() if kind in members)
        raise Problem(f"The name ends in .{suffix}, but the content is {'an' if actual == 'email' else 'a'} {actual}. Check that this is the right file, rename it and send it again.")
    return kind


def _kind_from_content(path: Path, name: str) -> str:
    with path.open("rb") as f:
        head = f.read(4096)
    if not head:
        raise Problem("This file is empty.")
    if head.lstrip(b"\xef\xbb\xbf\r\n\t ").startswith(b"%PDF-"):
        return "pdf"
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return _office_zip(path)
    if head.startswith(olefile.MAGIC):
        return _old_office(path)
    for magic, kind in PICTURES.items():
        if head.startswith(magic):
            return kind
    if head[4:8] == b"ftyp" and head[8:12] in HEIC_BRANDS:
        return "heic"
    return _text_kind(path, name)


def _office_zip(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            _check_expansion(entries, path.stat().st_size)
            if any(e.flag_bits & 1 for e in entries):
                raise Problem(PASSWORD)
            names = {e.filename for e in entries}
            types = z.read("[Content_Types].xml").lower() if "[Content_Types].xml" in names else b""
            if b"macroenabled" in types or any(n.lower().endswith("vbaproject.bin") for n in names):
                raise Problem(MACROS)
            kind = "xlsx" if "xl/workbook.xml" in names else "docx" if "word/document.xml" in names else None
            if "xl/workbook.bin" in names:
                raise Problem("This is an Excel binary workbook. Save it as .xlsx and send it again.")
            if kind is None:
                raise Problem(UNKNOWN if types else "We can't open archives. Send the files inside it one by one.")
            _check_xml(z, entries)
            return kind
    except (zipfile.BadZipFile, NotImplementedError, EOFError, OSError, RuntimeError) as e:
        raise Problem(DAMAGED) from e


def _check_expansion(entries: list[zipfile.ZipInfo], size: int) -> None:
    """The declared sizes can be trusted here: Python stops reading an entry at the size it declares."""
    total = sum(e.file_size for e in entries)
    if len(entries) > limits.MAX_ZIP_ENTRIES or total > limits.MAX_UNZIPPED or total > size * limits.MAX_ZIP_RATIO:
        raise Problem(EXPANDS)


def _check_xml(z: zipfile.ZipFile, entries: list[zipfile.ZipInfo]) -> None:
    """Office files never declare entities, and never need to load anything from another computer when opened."""
    for entry in entries:
        if not entry.filename.lower().endswith((".xml", ".rels", ".vml")):
            continue
        text = z.read(entry).replace(b"\0", b"")  # Also finds these words in UTF-16
        if b"<!DOCTYPE" in text or b"<!ENTITY" in text:
            raise Problem("This file contains instructions that Office files should not have, so we did not open it.")
        if entry.filename.endswith(".rels") and any(_loads_from_elsewhere(r) for r in re.findall(rb"<(?:\w+:)?Relationship\b[^>]*>", text)):
            raise Problem("This file loads content from another computer. Remove the link and send it again.")


def _loads_from_elsewhere(relationship: bytes) -> bool:
    """Ordinary hyperlinks are fine: nothing follows them, and conversion drops them."""
    r = relationship.lower()
    outside = re.search(rb"targetmode\s*=\s*[\"']external", r) and re.search(rb"target\s*=\s*[\"'](https?:|ftp:|\\\\|file:/*\\\\)", r)
    return bool(outside) and b"/hyperlink" not in r and b"/externallinkpath" not in r


def _old_office(path: Path) -> str:
    try:
        with olefile.OleFileIO(path) as ole:
            streams = {"/".join(p).lower() for p in ole.listdir()}
    except Exception as e:
        raise Problem(DAMAGED) from e
    if "encryptedpackage" in streams:
        raise Problem(PASSWORD)
    if "__properties_version1.0" in streams:
        return "msg"
    if any("vba" in s.split("/")[0] or s.endswith("/vba/dir") for s in streams):
        raise Problem(MACROS)
    if streams & {"workbook", "book"}:
        return "xls"
    if "worddocument" in streams:
        raise Problem("This is an old Word file. Save it as .docx or PDF and send it again.")
    raise Problem(UNKNOWN)


def _text_kind(path: Path, name: str) -> str:
    text = read_text(path)
    start = text.lstrip()[:200].lower()
    if start.startswith(("<", "{\\rtf", "#!")):
        raise Problem(UNKNOWN)
    headers = ANY_HEADERS.match(text)
    if headers and (EMAIL_ONLY_HEADERS.search(headers[0]) or name.lower().endswith(".eml")):
        return "eml"
    return "csv" if name.lower().endswith((".csv", ".tsv")) else "txt"


def read_text(path: Path) -> str:
    """Refuses anything that isn't text. Programs and other binary files contain control characters."""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeError:
            continue
        if re.search(r"[\x00-\x08\x0e-\x1a\x1c-\x1f]", text):
            break
        if not text.strip():
            raise Problem("This file is empty.")
        return text
    raise Problem(UNKNOWN)
