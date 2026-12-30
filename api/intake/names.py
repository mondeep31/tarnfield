"""File names. What people typed is cleaned for showing. Nothing they typed is ever used as a path."""
import re
import unicodedata


def clean(name: str | None) -> str:
    """Keeps letters, digits and a few safe marks, so the name can also be a file name in a folder we made."""
    name = unicodedata.normalize("NFC", (name or "").replace("\\", "/")).rsplit("/", 1)[-1]
    name = re.sub(r"[^\w .,()&+-]+", "_", name)
    name = re.sub(r"[\s_]*\s[\s_]*", " ", re.sub(r"\.{2,}", ".", name)).strip(" ._-")
    stem, dot, suffix = name.rpartition(".")
    if dot and 0 < len(suffix) <= 5:
        return f"{stem[:70].strip()}.{suffix}"
    return name[:75].strip() or "Unnamed file"


def stem(name: str) -> str:
    before, dot, suffix = name.rpartition(".")
    return before.strip(" .") or "Unnamed file" if dot and 0 < len(suffix) <= 5 else name


def unused(name: str, suffix: str, taken: set[str]) -> str:
    """Names are compared without case, because some disks do."""
    base, n = stem(name), 1
    while (candidate := f"{base}{f' ({n})' if n > 1 else ''}{suffix}").lower() in taken:
        n += 1
    taken.add(candidate.lower())
    return candidate
