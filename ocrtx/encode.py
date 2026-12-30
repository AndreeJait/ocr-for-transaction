"""Words + boxes -> token ids. Shared by training and inference."""
from .schema import extent, norm_box, reading_order, split_words

MAX = 510


def words_of(segs, tags=None):
    """Flatten to words in reading order. Returns [(word, box0-1000, tag, row, segment)]."""
    ext = extent(segs); idx = {id(s): i for i, s in enumerate(segs)}; out = []
    for ri, row in enumerate(reading_order(segs)):
        for s in row:
            i = idx[id(s)]
            for j, (w, b) in enumerate(split_words(s)):
                out.append((w, norm_box(b, ext), tags[i][j] if tags else None, ri, i))
    return out


def chunks(tok, words):
    """Yield (ids, boxes, word_index) of at most MAX tokens; tok is a tokenizers.Tokenizer."""
    ids, boxes, wi = [], [], []
    for k, w in enumerate(words):
        t = tok.encode(" " + w[0], add_special_tokens=False).ids[:40]
        if len(ids) + len(t) > MAX:
            yield ids, boxes, wi
            ids, boxes, wi = [], [], []
        ids += t; boxes += [w[1]] * len(t); wi += [k] * len(t)
    if ids: yield ids, boxes, wi
