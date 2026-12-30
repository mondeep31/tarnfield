"""Turns pictures into PDF pages."""
from collections.abc import Iterator
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps, ImageSequence

from . import limits
from .pdf import TOO_MANY_PAGES
from .problems import DAMAGED, Problem

FORMATS = {"png": "PNG", "jpg": "JPEG", "tif": "TIFF", "heic": "HEIF"}
LETTER_INCHES = 11
pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = limits.MAX_PIXELS


def to_pdf(source: Path, kind: str, target: Path) -> int:
    try:
        # Opening reads only the header. The size is checked before any pixels are unpacked.
        with Image.open(source, formats=[FORMATS[kind]]) as image:
            _check_size(image)
            count = getattr(image, "n_frames", 1) if kind == "tif" else 1
            if count > limits.MAX_PAGES:
                raise Problem(TOO_MANY_PAGES)
            pages = _pages(image, count)
            first = next(pages)
            first.save(target, "PDF", save_all=True, append_images=pages, resolution=max(first.size) / LETTER_INCHES, quality=90)
            return count
    except (Problem, MemoryError):
        raise
    except Image.DecompressionBombError as e:
        raise Problem(_too_big()) from e
    except Exception as e:  # Picture decoders raise almost anything on bad input.
        raise Problem(DAMAGED) from e


def _too_big() -> str:
    return f"This picture is over {limits.MAX_PIXELS // 1_000_000} megapixels. Send a smaller copy."


def _check_size(image: Image.Image) -> None:
    if image.width * image.height > limits.MAX_PIXELS:
        raise Problem(_too_big())
    if max(image.size) < limits.SMALLEST_SIDE:
        raise Problem("This picture is too small to read.")


def _pages(image: Image.Image, count: int) -> Iterator[Image.Image]:
    for frame in ImageSequence.Iterator(image) if count > 1 else [image]:
        _check_size(frame)
        page = ImageOps.exif_transpose(frame).convert("RGB")
        page.thumbnail((limits.LONGEST_SIDE, limits.LONGEST_SIDE))
        yield page
