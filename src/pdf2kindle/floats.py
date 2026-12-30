"""Text that runs beside a picture.

A picture narrower than the text pushes the lines next to it aside. Judged by
the page margins every one of those lines looks indented or cut short, so each
gets the margins the picture left it. The picture's own caption, which shares
rows with that text, goes to the picture.
"""

from __future__ import annotations

import pymupdf

from .inline import join_lines, line_runs
from .judge import caption_label
from .model import Figure, Line, PageData
from .stats import DocStats


def wrap_around(pg: PageData, lines: list[Line], figures: list[tuple[pymupdf.Rect, Figure]], st: DocStats) -> tuple[list[Line], dict[int, float]]:
    """Lines without the captions of floating pictures, and the right margin
    of each line (by id) that runs beside one. Lines pushed in by a picture on
    their left have ``inset`` set, which puts them back at the text margin."""
    left, right = st.left[pg.index], st.right[pg.index]
    em = st.body_size
    margins: dict[int, float] = {}
    for rect, fig in sorted(figures, key=lambda f: f[0].y0):
        if rect.width > 0.75 * (right - left):
            continue
        on_right = rect.x1 > right - 1.5 * em
        if on_right == (rect.x0 < left + 1.5 * em):
            continue  # centred: nothing runs beside it
        edge = rect.x0 - 2 if on_right else rect.x1 + 2
        lines, caption = _take_caption(lines, rect, edge, on_right, st)
        if caption:
            fig.caption = join_lines([line_runs(ln, pg.links) for ln in caption])
        bottom = max([rect.y1] + [ln.y1 for ln in caption])

        clear = [ln for ln in lines if (ln.x1 <= edge + 2 if on_right else ln.x0 >= edge - 2) and id(ln) not in margins]
        beside = [ln for ln in clear if ln.y1 > rect.y0 + 2 and (ln.y0 + ln.y1) / 2 < bottom]
        if not beside:
            continue
        # the space below a picture can hold back one more line
        below = [ln for ln in clear if (ln.y0 + ln.y1) / 2 >= bottom and ln.y0 < bottom + st.pitch]
        if on_right:
            margin = max(max(ln.x1 for ln in beside), rect.x0 - 1.2 * em)
            beside += [ln for ln in below if margin - ln.x1 < em]
        else:
            column = min(min(ln.x0 for ln in beside), rect.x1 + 1.2 * em)
            beside += [ln for ln in below if abs(ln.x0 - column) < 2]
            margin = right - (column - left)
            for ln in beside:
                ln.inset = column - left
                ln.recompute()
        for ln in beside:
            margins[id(ln)] = margin
    return lines, margins


def _take_caption(lines: list[Line], rect: pymupdf.Rect, edge: float, on_right: bool, st: DocStats) -> tuple[list[Line], list[Line]]:
    """Separate the caption under a picture from the text sharing its rows."""
    out: list[Line] = []
    caption: list[Line] = []
    done = False
    for ln in sorted(lines, key=lambda ln: (ln.baseline, ln.x0)):
        if done or ln.role or ln.y0 < rect.y1 - 2:
            out.append(ln)
            continue
        text, own = _split_at(ln, edge, on_right, st.body_size)
        if own is None:
            done = bool(caption) and ln.x0 < rect.x1 and ln.x1 > rect.x0
        elif caption:
            last = caption[-1]
            done = own.baseline - last.baseline > 1.6 * st.pitch_for(last.size) or abs(own.size - last.size) > 0.4
        else:
            done = own.y0 > rect.y1 + 1.5 * st.pitch
            if not done and caption_label(own.text.strip(), loose=True) != "figure":
                own = None
        if done or own is None:
            out.append(ln)
            continue
        own.role = "figure"
        caption.append(own)
        if text is not None:
            out.append(text)
    return out, caption


def _split_at(ln: Line, edge: float, on_right: bool, em: float) -> tuple[Line | None, Line | None]:
    """(text beside the picture, part in the picture's column) of a line."""
    inked = [s for s in ln.spans if s.text.strip()]
    first = [s for s in inked if (s.x0 + s.x1) / 2 < edge]
    second = [s for s in inked if (s.x0 + s.x1) / 2 >= edge]
    if first and second and min(s.x0 for s in second) - max(s.x1 for s in first) < 0.4 * em:
        return ln, None  # one line of text running across
    text, own = (first, second) if on_right else (second, first)
    if own and (min(s.x0 for s in own) < edge if on_right else max(s.x1 for s in own) > edge + 0.5 * em):
        return ln, None
    if not own:
        return ln, None
    return (Line(spans=text, page=ln.page) if text else None), Line(spans=own, page=ln.page)
