"""Rebuilds spreadsheets with values only: no formulas, links, comments or objects. Cells stay where they were."""
import csv
import io
import re
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from posixpath import join, normpath
from xml.etree import ElementTree

import xlrd
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from . import limits
from .kinds import read_text
from .problems import DAMAGED, PASSWORD, TOO_MUCH, Problem

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
Value = str | int | float | bool | date | datetime | time | timedelta


class _Copy:
    def __init__(self) -> None:
        self.book = Workbook()
        self.book.remove(self.book.active)
        self.count = 0

    def sheet(self, title: str) -> None:
        self.ws = self.book.create_sheet(title)
        self.rows = self.columns = 0

    def put(self, row: int, column: int, value: Value | None, number_format: str | None = None) -> None:
        if value is None or value == "":
            return
        self.count, self.rows, self.columns = self.count + 1, max(self.rows, row), max(self.columns, column)
        if self.count > limits.MAX_CELLS or self.rows * self.columns > limits.MAX_GRID:
            raise Problem(f"This spreadsheet is too large. Send one with up to {limits.MAX_CELLS:,} filled cells.")
        cell = self.ws.cell(row, column, ILLEGAL_CHARACTERS_RE.sub("", value)[:32_000] if isinstance(value, str) else value)
        if isinstance(value, str):
            cell.data_type = "s"  # Otherwise text that starts with "=" would become a live formula.
        elif number_format:
            cell.number_format = number_format

    def save(self, target: Path) -> str:
        if not self.count:
            raise Problem("This spreadsheet is empty.")
        self.book.save(target)
        return " ".join(str(c.value) for ws in self.book for row in ws.iter_rows() for c in row if isinstance(c.value, str))


def from_xlsx(source: Path, target: Path) -> str:
    """Returns the text found, for the check that this is about insurance."""
    try:
        if unsaved := _formulas_without_results(source):
            raise Problem(f"Some cells haven't been calculated ({', '.join(unsaved[:4])}{' and more' if len(unsaved) > 4 else ''}). Open the file in Excel, save it and send it again.")
        copy = _Copy()
        with source.open("rb") as f:  # Given a path, openpyxl would insist on the file extension.
            book = load_workbook(f, data_only=True, keep_links=False)
        for ws in book.worksheets:
            copy.sheet(ws.title)
            for row in ws.iter_rows() if ws.max_row * ws.max_column <= limits.MAX_GRID else _filled(ws):
                for cell in row:
                    copy.put(cell.row, cell.column, cell.value, cell.number_format)
        return copy.save(target)
    except (Problem, MemoryError):
        raise
    except Exception as e:
        raise Problem(DAMAGED) from e


def _filled(ws) -> list:
    """One stray cell at the far corner makes a sheet of billions of cells. This visits only the ones that exist."""
    return [ws._cells.values()]


def _formulas_without_results(source: Path) -> list[str]:
    """Excel saves each formula's last result. Other programs may not, and openpyxl then reports an empty cell, which would hide a gap."""
    found = []
    with zipfile.ZipFile(source) as z:
        targets = {r.get("Id"): r.get("Target", "") for r in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        for sheet in ElementTree.fromstring(z.read("xl/workbook.xml")).iter(f"{MAIN}sheet"):
            target = targets.get(sheet.get(RELATION), "")
            path = target.lstrip("/") if target.startswith("/") else normpath(join("xl", target))
            if path not in z.namelist():
                continue
            with z.open(path) as xml:
                for _, cell in ElementTree.iterparse(xml):
                    if cell.tag == f"{MAIN}c":
                        # In a text cell an empty <v> is a real answer: the formula gave empty text.
                        no_result = not cell.findtext(f"{MAIN}v") and cell.get("t") != "str"
                        if cell.find(f"{MAIN}f") is not None and no_result:
                            found.append(f"{sheet.get('name')} {cell.get('r')}")
                        cell.clear()
    return found


def from_xls(source: Path, target: Path) -> str:
    try:
        copy, book = _Copy(), xlrd.open_workbook(source, logfile=io.StringIO())
        for sheet in book.sheets():
            copy.sheet(sheet.name)
            for r in range(sheet.nrows):
                for c in range(sheet.ncols):
                    copy.put(r + 1, c + 1, *_old_value(sheet.cell(r, c), book.datemode))
        return copy.save(target)
    except (Problem, MemoryError):
        raise
    except Exception as e:
        raise Problem(PASSWORD if "encrypted" in str(e).lower() else DAMAGED) from e


def _old_value(cell: xlrd.sheet.Cell, datemode: int) -> tuple[Value | None, str | None]:
    match cell.ctype:
        case xlrd.XL_CELL_DATE:
            when = xlrd.xldate_as_datetime(cell.value, datemode)
            return when, "yyyy-mm-dd" if when.time() == time() else "yyyy-mm-dd hh:mm"
        case xlrd.XL_CELL_BOOLEAN:
            return bool(cell.value), None
        case xlrd.XL_CELL_ERROR:
            return xlrd.error_text_from_code.get(cell.value, "#ERROR"), None
        case xlrd.XL_CELL_NUMBER:
            return int(cell.value) if cell.value == int(cell.value) else cell.value, None
    return cell.value or None, None


def from_csv(source: Path, target: Path) -> str:
    text = read_text(source)
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], ",;\t|")
    except csv.Error:
        dialect = csv.excel
    copy = _Copy()
    copy.sheet("Sheet1")
    try:
        for r, row in enumerate(csv.reader(io.StringIO(text), dialect), 1):
            for c, value in enumerate(row, 1):
                copy.put(r, c, _number_or_text(value.strip()))
    except csv.Error as e:
        raise Problem(DAMAGED if "field larger" not in str(e) else TOO_MUCH) from e
    return copy.save(target)


def _number_or_text(value: str) -> str | int | float:
    """Only what is plainly a number. "00-4418207", "02134" and "1/2" stay as written."""
    if re.fullmatch(r"-?\$?(0|[1-9]\d{0,14}|[1-9]\d{0,2}(,\d{3}){1,4})(\.\d{1,6})?", value):
        plain = value.replace("$", "").replace(",", "")
        return float(plain) if "." in plain else int(plain)
    return value
