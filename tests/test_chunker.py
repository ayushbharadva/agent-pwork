from app.chunker import MAX_CHARS, Page, split, title_of

TABLE = "<table><tr><td>Policy number</td><td>MH-4471</td></tr><tr><td>A</td><td>B</td><td>&amp; C</td></tr></table>"


def test_a_table_becomes_simple_lines():
    (piece,) = split([Page(1, ["Suraksha Motor Insurance", TABLE])])
    assert piece.text == "Suraksha Motor Insurance\nPolicy number: MH-4471\nA | B | & C"


def test_long_text_is_split_between_lines_and_nothing_is_lost():
    lines = [f"Line {number} has some words in it" for number in range(100)]
    pieces = split([Page(1, ["\n".join(lines)])])
    assert len(pieces) > 1
    assert all(len(piece.text) <= MAX_CHARS for piece in pieces)
    assert "\n".join(piece.text for piece in pieces).splitlines() == lines


def test_one_very_long_line_is_cut_between_words():
    text = "word " * 400
    pieces = split([Page(1, [text])])
    assert all(len(piece.text) <= MAX_CHARS for piece in pieces)
    assert " ".join(piece.text for piece in pieces).split() == text.split()


def test_a_chunk_never_mixes_two_pages():
    assert [piece.page for piece in split([Page(1, ["one"]), Page(2, ["two"])])] == [1, 2]


def test_empty_pages_give_no_chunks():
    assert split([Page(1, []), Page(2, ["  "])]) == []


def test_title_is_the_first_two_lines():
    assert title_of([Page(1, ["Suraksha Motor Insurance", "Policy schedule", TABLE])]) == (
        "Suraksha Motor Insurance, Policy schedule"
    )
