"""Show a paper as pictures, one per page. They look the same in every browser and on every phone."""

import io
from pathlib import Path
from threading import Lock

import pypdfium2 as pdfium

WIDTH = 1200  # sharp enough to read small print
MAX_HEIGHT = 3000  # a trick page could be kilometres long and fill our memory
IMAGE_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}

one_at_a_time = Lock()  # PDFium breaks when two requests use it at the same moment


class NoSuchPage(Exception):
    pass


def count_pages(path: Path) -> int:
    """0 means that the file is broken and we cannot show it."""
    if path.suffix in IMAGE_TYPES:
        return 1
    try:
        with one_at_a_time, pdfium.PdfDocument(path) as pdf:
            return len(pdf)
    except pdfium.PdfiumError:
        return 0


def picture(path: Path, number: int) -> tuple[bytes, str]:
    """One page as a picture, and the type of the picture. The first page is number 1."""
    if number < 1:
        raise NoSuchPage(f"There is no page {number}")
    if path.suffix in IMAGE_TYPES:
        if number > 1:
            raise NoSuchPage("A photo has only one page")
        return path.read_bytes(), IMAGE_TYPES[path.suffix]
    try:
        with one_at_a_time, pdfium.PdfDocument(path) as pdf:
            if number > len(pdf):
                raise NoSuchPage(f"This paper has {len(pdf)} pages")
            page = pdf[number - 1]
            width, height = page.get_size()
            image = page.render(scale=min(WIDTH / width, MAX_HEIGHT / height)).to_pil()
    except pdfium.PdfiumError:
        raise NoSuchPage("This file is broken, so we cannot show it") from None
    file = io.BytesIO()
    image.save(file, "PNG")
    return file.getvalue(), "image/png"
