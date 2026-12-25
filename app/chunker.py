"""Cut the text of a paper into small pieces, called chunks."""

from dataclasses import dataclass
from html.parser import HTMLParser
from textwrap import wrap

MAX_CHARS = 500  # about 5 to 8 lines


@dataclass(frozen=True)
class Page:
    number: int
    blocks: list[str]  # headings, paragraphs and tables, in reading order


@dataclass(frozen=True)
class Piece:
    page: int
    text: str


def split(pages: list[Page]) -> list[Piece]:
    """Fill a chunk line by line. A line is never cut, unless it is too long by itself."""
    pieces = []
    for page in pages:
        lines = [part for block in page.blocks for line in to_lines(block) for part in wrap(line, MAX_CHARS)]
        current = ""
        for line in lines:
            if current and len(current) + 1 + len(line) > MAX_CHARS:
                pieces.append(Piece(page.number, current))
                current = ""
            current = f"{current}\n{line}" if current else line
        if current:
            pieces.append(Piece(page.number, current))
    return pieces


def title_of(pages: list[Page]) -> str:
    """The first two lines, for example 'Suraksha Motor Insurance, Policy schedule'."""
    lines = [line for page in pages[:1] for block in page.blocks for line in to_lines(block)]
    return ", ".join(lines[:2])[:200]


def to_lines(block: str) -> list[str]:
    if "<table" not in block.lower():
        return [line.strip() for line in block.splitlines() if line.strip()]
    table = TableReader()
    table.feed(block)
    return [": ".join(row) if len(row) == 2 else " | ".join(row) for row in table.rows if any(row)]


class TableReader(HTMLParser):
    """Sarvam returns tables as HTML. We want simple lines: 'Policy number: MH-4471'."""

    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append("")
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.in_cell = False

    def handle_data(self, data):
        if self.in_cell:
            self.rows[-1][-1] = f"{self.rows[-1][-1]} {data.strip()}".strip()
