"""Shared label set and text segments."""
from dataclasses import dataclass

FIELDS = ["AMOUNT", "FEE", "TOTAL", "RECEIVER", "RECEIVER_ACCOUNT", "RECEIVER_BANK",
          "SENDER", "SENDER_ACCOUNT", "SENDER_BANK", "REFERENCE", "MERCHANT", "DATE",
          "ITEM_NAME", "ITEM_QTY", "ITEM_PRICE",   # ITEM_PRICE is the line total
          "ITEM_UNIT_PRICE", "SUBTOTAL", "TAX", "DISCOUNT"]
LABELS = ["O"] + FIELDS   # neighbouring words with the same label form one value
LABEL2ID = {l: i for i, l in enumerate(LABELS)}


@dataclass
class Seg:
    """One OCR text line. box = x0, y0, x1, y1 in pixels."""
    text: str
    box: tuple

    @property
    def cy(self): return (self.box[1] + self.box[3]) / 2
    @property
    def h(self): return self.box[3] - self.box[1]


def reading_order(segs):
    """Sort top-to-bottom, then left-to-right inside a visual row."""
    rows = []
    for s in sorted(segs, key=lambda s: s.cy):
        if rows and abs(s.cy - sum(r.cy for r in rows[-1]) / len(rows[-1])) < 0.5 * min(s.h, rows[-1][-1].h):
            rows[-1].append(s)
        else:
            rows.append([s])
    return [sorted(r, key=lambda s: s.box[0]) for r in rows]


def split_words(seg):
    """Split a line into (word, box); width is shared by character count.
    Training and inference both use this, so the model sees the same geometry."""
    x0, y0, x1, y1 = seg.box
    n = max(len(seg.text), 1)
    out, i = [], 0
    for w in seg.text.split():
        i = seg.text.index(w, i)
        out.append((w, (x0 + (x1 - x0) * i / n, y0, x0 + (x1 - x0) * (i + len(w)) / n, y1)))
        i += len(w)
    return out


def norm_box(b, extent):
    x0, y0, x1, y1 = extent
    w, h = max(x1 - x0, 1), max(y1 - y0, 1)
    f = lambda v: int(max(0, min(1000, v)))
    return [f(1000 * (b[0] - x0) / w), f(1000 * (b[1] - y0) / h), f(1000 * (b[2] - x0) / w), f(1000 * (b[3] - y0) / h)]


def extent(segs):
    """Bounding box of all text, so margins and photo backgrounds don't shift positions."""
    return (min(s.box[0] for s in segs), min(s.box[1] for s in segs),
            max(s.box[2] for s in segs), max(s.box[3] for s in segs))
