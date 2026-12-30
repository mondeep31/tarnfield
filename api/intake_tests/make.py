"""Builds good and hostile files for the tests."""
import io
import struct
import zipfile
import zlib
from email.message import EmailMessage

import docx
import pillow_heif
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from reportlab.pdfgen.canvas import Canvas

pillow_heif.register_heif_opener()
WORDS = "Insurance application. Total insured value 48200000. Policy premium."
EXE = b"MZ\x90\0\x03\0\0\0" + b"\0" * 200


def pdf(*pages: str, form: str | None = None) -> bytes:
    out = io.BytesIO()
    canvas = Canvas(out)
    for text in pages or (WORDS,):
        canvas.drawString(72, 720, text)
        if form:
            canvas.acroForm.textfield(name="insured", value=form, x=72, y=600, width=300)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def active_pdf() -> bytes:
    """Opens a script, carries a program, and is also a ZIP archive."""
    writer = PdfWriter(io.BytesIO(pdf()))
    script = DictionaryObject({NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert('SCRIPTMARK')")})
    writer.root_object[NameObject("/OpenAction")] = script
    writer.add_attachment("run.exe", EXE + b"PROGRAMMARK")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue() + zipped({"ZIPMARK.txt": b"x"})


def locked_pdf() -> bytes:
    from reportlab.lib.pdfencrypt import StandardEncryption
    out = io.BytesIO()
    canvas = Canvas(out, encrypt=StandardEncryption("secret"))
    canvas.drawString(72, 720, WORDS)
    canvas.save()
    return out.getvalue()


def xlsx(rows: list[list], change=None) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if change:
        change(book)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def repacked(original: bytes, changes: dict[str, bytes | None]) -> bytes:
    """The same archive with some entries replaced, added, or removed."""
    with zipfile.ZipFile(io.BytesIO(original)) as z:
        entries = {n: z.read(n) for n in z.namelist()}
    return zipped({n: d for n, d in {**entries, **changes}.items() if d is not None})


def zipped(entries: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return out.getvalue()


def word(*paragraphs: str, table: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    if table:
        t = document.add_table(len(table), len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                t.cell(r, c).text = value
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def picture(kind: str, size: tuple[int, int] = (800, 600), pages: int = 1) -> bytes:
    out = io.BytesIO()
    frames = [Image.effect_noise(size, 60).convert("RGB") for _ in range(pages)]
    more = {"save_all": True, "append_images": frames[1:]} if pages > 1 else {}
    frames[0].save(out, kind, **more)
    return out.getvalue()


def huge_png_header() -> bytes:
    """A few bytes that claim to be 10 gigapixels."""
    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 100_000, 100_000, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0" * 1000)) + chunk(b"IEND", b"")


def eml(body: str = WORDS, attachments: list[tuple[str, bytes]] = [], inner: bytes | None = None) -> bytes:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = "Dev <dev@example.com>", "submissions@example.com", "New submission"
    message.set_content(body)
    for name, data in attachments:
        message.add_attachment(data, maintype="application", subtype="pdf", filename=name)
    if inner:
        import email
        import email.policy
        message.add_attachment(email.message_from_bytes(inner, policy=email.policy.default))
    return message.as_bytes()


def msg(body: str, attachments: list[tuple[str, bytes]]) -> bytes:
    """A minimal Outlook message. No installed library writes them."""
    def folder(header: int, more: list[tuple[int, int, int]], values: list[tuple[int, int, bytes]]) -> list[tuple[str, bytes]]:
        """Each value is a stream of its own, listed in the folder's index."""
        index = b"".join(struct.pack("<HHIQ", kind, tag, 6, value) for tag, kind, value in [*more, *[(t, k, len(v)) for t, k, v in values]])
        return [("__properties_version1.0", b"\0" * header + index), *[(f"__substg1.0_{tag:04X}{kind:04X}", value) for tag, kind, value in values]]

    def text(tag: int, value: str) -> tuple[int, int, bytes]:
        return tag, 0x001F, value.encode("utf-16-le")

    root = folder(32, [], [text(0x001A, "IPM.Note"), text(0x0037, "New submission"), text(0x0C1A, "Dev"), text(0x1000, body)])
    for n, (name, data) in enumerate(attachments):
        root.append((f"__attach_version1.0_#{n:08X}", folder(8, [(0x3705, 3, 1)], [text(0x3707, name), (0x3701, 0x0102, data)])))
    return _compound(root)


def _compound(root: list) -> bytes:
    """The container old Office files use: a small file system. Streams under 4 KB are packed into one shared stream."""
    end, unused, fat_mark = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD
    big, small = ([], []), ([], [])  # Sectors, and which one follows each
    entries = []

    def store(data: bytes, where: tuple[list, list], size: int) -> int:
        sectors, follows = where
        first, parts = len(sectors), [data[i:i + size].ljust(size, b"\0") for i in range(0, len(data), size)]
        sectors.extend(parts)
        follows.extend([*range(first + 1, first + len(parts)), end])
        return first

    def fill(parent: int, children: list) -> None:
        link = (parent, "child")
        for name, content in children:
            is_folder = isinstance(content, list)
            first = 0 if is_folder else store(content, small, 64) if len(content) < 4096 else store(content, big, 512)
            entries.append({"name": name, "kind": 1 if is_folder else 2, "next": unused, "child": unused, "first": first, "size": 0 if is_folder else len(content)})
            at = len(entries) - 1
            entries[link[0]][link[1]] = at  # A plain list of siblings is enough for readers.
            link = (at, "next")
            if is_folder:
                fill(at, content)

    entries.append({"name": "Root Entry", "kind": 5, "next": unused, "child": unused, "first": 0, "size": 0})
    fill(0, root)
    shared = b"".join(small[0])
    entries[0].update(first=store(shared, big, 512), size=len(shared))
    small_fat = store(struct.pack(f"<{len(small[1])}I", *small[1]).ljust(-(-len(small[1]) // 128) * 512, b"\xff"), big, 512)
    table = b"".join(e["name"].encode("utf-16-le").ljust(64, b"\0") + struct.pack("<HBBIII", len(e["name"]) * 2 + 2, e["kind"], 1, unused, e["next"], e["child"])
                     + b"\0" * 36 + struct.pack("<IQ", e["first"], e["size"]) for e in entries)
    directory = store(table, big, 512)
    sectors, follows = big
    fat_count = next(n for n in range(1, 100) if len(follows) + n <= n * 128)
    fat_at = len(sectors)
    fat = struct.pack(f"<{len(follows) + fat_count}I", *follows, *[fat_mark] * fat_count).ljust(fat_count * 512, b"\xff")
    header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH6x", 0x3E, 3, 0xFFFE, 9, 6)
    header += struct.pack("<9I", 0, fat_count, directory, 0, 4096, small_fat, -(-len(small[1]) // 128), end, 0)
    return header + struct.pack("<109I", *range(fat_at, fat_at + fat_count), *[unused] * (109 - fat_count)) + b"".join(sectors) + fat
