"""Splits an email into its text and its attachments. The attachments go through the same checks as any other file."""
import email
import email.policy
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from oxmsg import Message

from .problems import DAMAGED, Problem

# Signatures and calendar entries. They are left out, not opened.
IGNORED = {"text/calendar", "text/vcard", "text/x-vcard", "application/pkcs7-signature", "application/x-pkcs7-signature", "application/pgp-signature"}
LOGO_BYTES = 40_000


@dataclass
class Mail:
    text: str
    attachments: list[tuple[str, bytes]] = field(default_factory=list)
    left_out: list[str] = field(default_factory=list)  # Logos, signatures and calendar entries, so the record can say so


class _Plain(HTMLParser):
    BREAKS = {"p", "br", "div", "tr", "li", "h1", "h2", "h3", "table"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.hidden += tag in ("script", "style")
        self.parts.append("\n" if tag in self.BREAKS else " | " if tag in ("td", "th") else "")

    def handle_endtag(self, tag: str) -> None:
        self.hidden -= tag in ("script", "style") and self.hidden > 0

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _from_html(html: str) -> str:
    plain = _Plain()
    plain.feed(html)
    return "\n".join(line for part in "".join(plain.parts).splitlines() if (line := " ".join(part.split()).strip("| ")))


def _compose(headers: list[tuple[str, object]], body: str) -> str:
    return "\n".join(f"{k}: {' '.join(str(v).split())}" for k, v in headers if v) + f"\n\n{body.strip()}\n"


def _is_logo(mime: str, inline: bool, data: bytes) -> bool:
    return inline and mime.startswith("image/") and len(data) < LOGO_BYTES


def open_eml(path: Path) -> Mail:
    try:
        message = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
        body = message.get_body(("plain", "html"))
        content = body.get_content() if body else ""
        text = _from_html(content) if body and body.get_content_subtype() == "html" else content
        mail = Mail(_compose([(h, message.get(h)) for h in ("From", "To", "Cc", "Date", "Subject")], text))
        _collect(message, body, mail)
        return mail
    except (MemoryError, RecursionError):
        raise
    except Exception as e:
        raise Problem(DAMAGED) from e


def _collect(part, body, mail: Mail) -> None:
    if part is body:
        return
    if part.get_content_type() in IGNORED:
        mail.left_out.append(part.get_filename() or part.get_content_type())
        return
    if part.get_content_type() == "message/rfc822":
        inner = part.get_payload(0)
        mail.attachments.append((part.get_filename() or f"{inner.get('Subject') or 'Attached email'}.eml", inner.as_bytes()))
    elif part.is_multipart():
        for child in part.iter_parts():
            _collect(child, body, mail)
    else:
        inline = part.get_content_disposition() != "attachment"
        data = part.get_payload(decode=True) or b""
        other_version_of_body = inline and not part.get_filename() and part.get_content_maintype() == "text"
        if _is_logo(part.get_content_type(), inline, data):
            mail.left_out.append(part.get_filename() or "Small picture")
        elif not other_version_of_body:
            mail.attachments.append((part.get_filename() or "Attachment", data))


def open_msg(path: Path) -> Mail:
    try:
        message = Message.load(str(path))
        body = message.body or _from_html(message.html_body or "")
        to = "; ".join(r.name or r.email_address for r in message.recipients)
        mail = Mail(_compose([("From", message.sender), ("To", to), ("Date", message.sent_date if message.sent_date and message.sent_date.year > 1970 else None), ("Subject", message.subject)], body))
        attached = [(a.file_name or "Attachment", a.mime_type or "", a.file_bytes) for a in message.attachments]
    except (MemoryError, RecursionError):
        raise
    except Exception as e:
        raise Problem(DAMAGED) from e
    for name, mime, data in attached:
        if data is None:
            raise Problem(f"The attachment \"{name}\" is stored inside this Outlook message in a way we can't open. Send it as a separate file.")
        if mime in IGNORED or _is_logo(mime, True, data):
            mail.left_out.append(name)
        else:
            mail.attachments.append((name, data))
    return mail
