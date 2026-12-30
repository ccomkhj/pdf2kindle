"""Pictures with text beside them, and panels with a title band."""

from __future__ import annotations

import pymupdf
import pytest

from pdf2kindle.config import Options
from pdf2kindle.convert import convert
from pdf2kindle.inline import runs_text
from pdf2kindle.model import Figure, Paragraph

LEFT, RIGHT, PITCH = 60, 400, 14
WORDS = ("the quick brown fox jumps over a lazy dog while seven wizards quietly boil "
         "nine jugs of liquid near an old stone bridge and nobody minds at all ").split()


def _fill(page, words: list[str], x0: float, x1: float, y: float, rows: int) -> float:
    """Set justified rows from an endless supply of words; returns the next y."""
    for _ in range(rows):
        row = [words.pop(0)]
        while pymupdf.get_text_length(" ".join(row + words[:1]), fontsize=10) <= x1 - x0:
            row.append(words.pop(0))
        width = sum(pymupdf.get_text_length(w, fontsize=10) for w in row)
        gap = (x1 - x0 - width) / (len(row) - 1)
        x = x0
        for w in row:
            page.insert_text((x, y), w, fontsize=10)
            x += pymupdf.get_text_length(w, fontsize=10) + gap
        y += PITCH
    return y


def _picture(page, rect: pymupdf.Rect) -> None:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.clear_with(120)
    page.insert_image(rect, pixmap=pix, keep_proportion=False)


def _paragraphs(book, page: int) -> list[str]:
    return [runs_text(b.runs) for b in book.blocks if isinstance(b, Paragraph) and b.page == page]


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_paragraph_wrapped_around_a_picture_stays_whole(tmp_path, side):
    doc = pymupdf.open()
    plain = doc.new_page(width=460, height=640)
    y = _fill(plain, WORDS * 20, LEFT, RIGHT, 60, 36)  # what a normal page looks like
    plain.insert_text((LEFT, y), "Done.", fontsize=10)
    page = doc.new_page(width=460, height=640)
    words = ["Opening"] + WORDS * 20
    supply = list(words)
    y = _fill(page, supply, LEFT, RIGHT, 60, 3)
    pic = pymupdf.Rect(250, y - 8, RIGHT, y + 90) if side == "right" else pymupdf.Rect(LEFT, y - 8, 210, y + 90)
    _picture(page, pic)
    page.insert_text((pic.x0, pic.y1 + 12), "Figure 1.1 A grey square,", fontsize=9)
    page.insert_text((pic.x0, pic.y1 + 24), "seen from above", fontsize=9)
    column = (LEFT, 238) if side == "right" else (222, RIGHT)
    y = _fill(page, supply, *column, y, 9)
    y = _fill(page, supply, LEFT, RIGHT, y, 4)
    page.insert_text((LEFT, y), "ends here.", fontsize=10)
    _fill(page, ["Another"] + WORDS * 9, LEFT, RIGHT, y + 24, 12)
    doc.save(tmp_path / "wrap.pdf")

    book = convert(tmp_path / "wrap.pdf", Options())
    used = words[: len(words) - len(supply)]
    first, second = _paragraphs(book, 1)
    assert first == " ".join(used) + " ends here."
    assert second.startswith("Another")
    figures = [b for b in book.blocks if isinstance(b, Figure)]
    assert [runs_text(f.caption) for f in figures] == ["Figure 1.1 A grey square, seen from above"]


def test_paragraphs_ending_beside_a_picture_stay_apart(tmp_path):
    doc = pymupdf.open()
    plain = doc.new_page(width=460, height=640)
    y = _fill(plain, WORDS * 20, LEFT, RIGHT, 60, 36)
    plain.insert_text((LEFT, y), "Done.", fontsize=10)
    page = doc.new_page(width=460, height=640)
    _picture(page, pymupdf.Rect(250, 52, RIGHT, 200))
    y = _fill(page, ["First"] + WORDS * 9, LEFT, 238, 60, 3)
    page.insert_text((LEFT, y), "is over.", fontsize=10)
    y = _fill(page, ["Second"] + WORDS * 9, LEFT, 238, y + PITCH, 4)
    page.insert_text((LEFT, y), "is too.", fontsize=10)
    _fill(page, ["Third"] + WORDS * 20, LEFT, RIGHT, 220, 20)
    doc.save(tmp_path / "ends.pdf")

    starts = [t.split()[0] for t in _paragraphs(convert(tmp_path / "ends.pdf", Options()), 1)]
    assert starts == ["First", "Second", "Third"]


def test_a_panel_with_a_title_band_is_kept_as_text(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=460, height=640)
    y = _fill(page, WORDS * 20, LEFT, RIGHT, 60, 14)
    page.draw_rect((LEFT, y, RIGHT, y + 90), color=None, fill=(0.75, 0.73, 0.8))
    page.draw_rect((LEFT, y, RIGHT, y + 30), color=None, fill=(0.47, 0.18, 0.54))
    page.insert_text((LEFT + 10, y + 19), "Learning Outcomes", fontsize=10, color=(1, 1, 1))
    page.insert_text((LEFT + 10, y + 50), "Explain what a panel is for.", fontsize=9)
    page.insert_text((LEFT + 10, y + 74), "Tell a panel from a chart.", fontsize=9)
    _fill(page, WORDS * 20, LEFT, RIGHT, y + 120, 14)
    doc.save(tmp_path / "panel.pdf")

    book = convert(tmp_path / "panel.pdf", Options())
    assert not [b for b in book.blocks if isinstance(b, Figure)]
    boxed = " ".join(runs_text(b.runs) for b in book.blocks if b.boxed)
    assert boxed == "Learning Outcomes Explain what a panel is for. Tell a panel from a chart."
