"""Image -> structured transaction. Works with rules only; uses the model when its files exist."""
import json, os, re, threading, time
import numpy as np
from . import modelfile, normalize as N, rules
from .encode import chunks, words_of
from .schema import Seg, reading_order

MODEL_DIR = os.environ.get("OCRTX_MODEL", os.path.join(os.path.dirname(__file__), "..", "models"))
_ocr = None
_lock = threading.Lock()


def unglue(t):
    """'BNI•****366' / 'BSI-406' -> bank and number as separate words"""
    t = re.sub(r"[…⋯]+\s*(?=\d)", "••••", t)      # OCR may read mask dots as an ellipsis
    return re.sub(r"\b([A-Za-z]{3,})\s*([•·\-])\s*(?=[*•·\d][*•·\d ]{2,}$)", r"\1 \2 ", t)


THREADS = max(1, int(os.environ.get("OCRTX_THREADS", "2")))   # more threads than this fight each other inside Docker


def ocr_engine():
    global _ocr
    if _ocr is None:
        import logging
        from rapidocr import RapidOCR
        k = "EngineConfig.onnxruntime."
        _ocr = RapidOCR(params={k + "intra_op_num_threads": THREADS, k + "inter_op_num_threads": 1, "Global.text_score": 0.1})
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return _ocr


SURE = float(os.environ.get("OCRTX_SURE", "0.995"))   # lines read with at least this confidence are not read again
_flat = lambda t: re.sub(r"\s", "", t)


def reread(img, box, text, score):
    """Read a line again with a wider margin: tight crops lose word gaps, and one pixel can turn clear text into garbage.
    Same letters: keep the version with more word gaps. Different letters: keep the more confident one."""
    x0, y0, x1, y1 = box[:, 0].min(), box[:, 1].min(), box[:, 0].max(), box[:, 1].max(); H, W = img.shape[:2]; h = y1 - y0
    for q in (.2, .1):
        c = img[max(0, int(y0 - q * h)):min(H, int(y1 + q * h + 1)), max(0, int(x0 - q * h)):min(W, int(x1 + q * h + 1))]
        if min(c.shape[:2]) < 6: break
        r = ocr_engine()(c, use_det=False, use_cls=False)
        if r.txts:
            t, s = r.txts[0], float(r.scores[0])
            if _flat(t) == _flat(text): text, score = (t if t.count(" ") > text.count(" ") and s > .8 else text), max(s, score)
            elif s > score: text, score = t, s
        if score > .8: break      # the second margin is only for lines that are still unclear
    return text, score


def read_segments(img_bgr):
    with _lock:   # the OCR engine remembers its last mode, so requests must take turns
        return _read_segments(img_bgr)


def _read_segments(img_bgr):
    r = ocr_engine()(img_bgr, use_det=True, use_cls=True, use_rec=True)
    if r.boxes is None: return []
    out, boxes = [], []
    for b, t, s in zip(r.boxes, r.txts, r.scores):
        b = np.asarray(b)
        level = abs(b[1][1] - b[0][1]) < .05 * max(abs(b[1][0] - b[0][0]), 1)
        if s < SURE and level: t, s = reread(img_bgr, b, t, s)
        if s >= .5 and t.strip():
            boxes.append(b); out.append(Seg(unglue(t.strip()), (float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max()))))
    return deskew(out, boxes)


def deskew(segs, boxes):
    """Level the box positions of a tilted photo so rows line up."""
    if not len(segs): return segs
    b = np.asarray(boxes, float); d = b[:, 1] - b[:, 0]; w = np.hypot(*d.T)
    if not len(segs) or len(segs) != len(b): return segs
    long = w > np.median(w); ang = np.median(np.arctan2(d[long, 1], d[long, 0])) if long.any() else 0
    if abs(ang) < .01 or abs(ang) > .6: return segs
    c, s = np.cos(-ang), np.sin(-ang); out = []
    for seg, q in zip(segs, b):
        m = q.mean(0); cx, cy = m[0] * c - m[1] * s, m[0] * s + m[1] * c
        W, H = np.hypot(*(q[1] - q[0])), np.hypot(*(q[3] - q[0]))
        out.append(Seg(seg.text, (cx - W / 2, cy - H / 2, cx + W / 2, cy + H / 2)))
    return out


class Tagger:
    def __init__(self, d):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(os.path.join(d, "tokenizer.json"))
        self.cfg = json.load(open(os.path.join(d, "ocrtx.json")))
        so = ort.SessionOptions(); so.intra_op_num_threads = THREADS
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")   # leave the CPU to the OCR models
        self.s = ort.InferenceSession(os.path.join(d, "model.onnx"), so, providers=["CPUExecutionProvider"])

    def __call__(self, segs):
        """-> [(field, text, confidence, row)] spans in reading order"""
        ws = words_of(segs); names = self.cfg["labels"]; prob = np.zeros((len(ws), len(names))); cnt = np.zeros(len(ws))
        for ids, boxes, wi in chunks(self.tok, ws):
            ids = [self.cfg["bos"]] + ids + [self.cfg["eos"]]; bx = [[0] * 4] + boxes + [[0] * 4]
            z = self.s.run(None, {"input_ids": np.array([ids], "int64"), "bbox": np.array([bx], "int64"), "attention_mask": np.ones((1, len(ids)), "int64")})[0][0]
            p = np.exp(z - z.max(-1, keepdims=True)); p /= p.sum(-1, keepdims=True)
            for k, w in enumerate(wi): prob[w] += p[k + 1]; cnt[w] += 1
        prob /= np.maximum(cnt, 1)[:, None]
        lab = [names[p.argmax()] for p in prob]
        # account numbers split by OCR ("123-4** **56"): number-like neighbours on the same line belong together
        num = [w[0] in ("-", "_", ".") or bool(re.fullmatch(r"[\d*•·xX_.~\-]{2,}", w[0])) for w in ws]   # a lone bullet is a separator
        for order in (range(1, len(ws)), range(len(ws) - 2, -1, -1)):
            step = -1 if order.step > 0 else 1
            for i in order:
                j = i + step
                if lab[i] == "O" and lab[j].endswith("_ACCOUNT") and num[i] and num[j] and ws[i][4] == ws[j][4]: lab[i] = lab[j]
        return spans([(w[0], l, p.max(), w[3]) for w, l, p in zip(ws, lab, prob)])


def spans(tagged):
    out, prev = [], None
    for w, f, c, row in tagged:
        if f != "O":
            if prev == f and row - out[-1][3] <= (0 if f.startswith("ITEM_") else 1):   # items are joined row by row later
                o = out[-1]; o[1] += " " + w; o[2].append(c); o[3] = row
            else: out.append([f, w, [c], row])
        prev = f
    return [(f, t, float(np.mean(c)), r) for f, t, c, r in out]


CLEAN = {"AMOUNT": N.amount, "FEE": N.amount, "TOTAL": N.amount, "SUBTOTAL": N.amount, "TAX": N.amount, "DISCOUNT": N.amount,
         "ITEM_PRICE": N.amount, "ITEM_UNIT_PRICE": N.amount, "ITEM_QTY": N.quantity, "DATE": N.date, "REFERENCE": N.reference,
         "RECEIVER_ACCOUNT": N.account, "SENDER_ACCOUNT": N.account, "RECEIVER_BANK": N.bank, "SENDER_BANK": N.bank}
clean = lambda f, t: CLEAN.get(f, N.name)(t)


def group_items(sp):
    """Table rows -> items. A row with numbers starts an item. Rows with only a name belong to the item above
    (a wrapped description), or to the numbers below when those have no name of their own."""
    rows = {}
    for f, t, _, row in sp:
        if f.startswith("ITEM_"): rows.setdefault(row, {}).setdefault(f[5:].lower(), clean(f, t))
    items, wait = [], []
    for row in sorted(rows):
        r = {k: v for k, v in rows[row].items() if v is not None}
        if set(r) <= {"name"}:
            if r: wait.append(r["name"])
            continue
        if "name" in r:
            if wait and items: items[-1]["name"] = " ".join([items[-1].get("name", "")] + wait).strip()
            elif wait: items += [{"name": w} for w in wait]
        elif wait: r["name"] = " ".join(wait)
        wait = []; items.append(r)
    if wait and items and "price" in items[-1]: items[-1]["name"] = " ".join([items[-1].get("name", "")] + wait).strip()
    else: items += [{"name": w} for w in wait]
    first = next((n for n, i in enumerate(items) if "price" in i), 0)
    items = [i for n, i in enumerate(items) if n >= first or len(i) > 1]      # address lines above the table are not items
    return [{k: i[k] for k in ("name", "qty", "unit_price", "price") if k in i} for i in items if i.get("name")]


def from_spans(sp):
    vals = {}
    dates = [t for f, t, c, _ in sp if f == "DATE"]
    for f, t, c, _ in sp:
        if f != "DATE" and not f.startswith("ITEM_"):
            v = clean(f, t)
            if v is not None: vals.setdefault(f, {}); vals[f][v] = vals[f].get(v, 0) + c
    best = {f: max(d, key=d.get) for f, d in vals.items()}
    if dates:
        d = next((t for t in dates if N.date(t)), None)
        if d:
            iso = N.date(d)
            if "T" not in iso and (o := next((N.date(d + " " + t) for t in dates if t != d and "T" in (N.date(d + " " + t) or "")), None)): iso = o
            best["DATE"] = iso
    return best, group_items(sp)


def adds_up(v):
    a, f, t = (v.get(k) for k in ("AMOUNT", "FEE", "TOTAL"))
    if a is None or t is None: return None
    return abs(a + (f or 0) - t) < 1


def merge(model, rule):
    """Model first. Rules only fill a missing reference, date or headline amount, because they
    guess names badly. If the money doesn't add up, take a mix that does."""
    v = dict(model) if model else dict(rule)
    for k in ("REFERENCE", "DATE"):
        if k in rule: v.setdefault(k, rule[k])
    if "AMOUNT" not in v and "TOTAL" not in v: v.update({k: rule[k] for k in ("AMOUNT", "FEE", "TOTAL") if k in rule})
    if adds_up(v) is False:
        opts = {k: {x for x in (model.get(k), rule.get(k)) if x is not None} or {None} for k in ("AMOUNT", "FEE", "TOTAL")}
        for a in opts["AMOUNT"]:
            for f in opts["FEE"]:
                for t in opts["TOTAL"]:
                    c = dict(AMOUNT=a, FEE=f, TOTAL=t)
                    if adds_up(c): v.update(c); return v
    return v


_tagger = None
def tagger():
    global _tagger
    if _tagger is None: _tagger = Tagger(MODEL_DIR) if modelfile.join(MODEL_DIR) else False
    return _tagger


def extract_segments(segs, use="both"):
    rv = {k: c for k, t in rules.extract(segs).items() if (c := clean(k, t)) is not None} if segs else {}
    mv, items = from_spans(tagger()(segs)) if use != "rules" and tagger() and segs else ({}, [])
    v = rv if use == "rules" else mv if use == "model" else merge(mv, rv)
    return v, items


# Providers whose results were checked on real slips. Everything else is flagged for a person to check.
VERIFIED = {p.strip().lower() for p in os.environ.get("OCRTX_VERIFIED", "BCA").split(",") if p.strip()}


def incomplete(segs):
    """Labels whose own line has no value while the next line does: the first part was not read."""
    rows, out = reading_order(segs), []
    for row, nxt in zip(rows, rows[1:]):
        f, rest = rules._key(row[0].text)
        if f in CLEAN or f in ("RECEIVER", "MERCHANT"):
            if len(row) == 1 and not rest and len(nxt) == 1 and nxt[0].box[0] > row[0].box[2] and not rules._key(nxt[0].text)[0] \
               and nxt[0].box[1] - row[0].box[3] < 1.5 * row[0].h: out.append(f.lower())
    return out


def check_items(items, v):
    """None = nothing to check, True = the numbers agree, False = they don't."""
    near = lambda a, b: abs(a - b) <= max(1, .005 * abs(b))
    priced = [i for i in items if i.get("price") is not None]
    if len(items) < 1 or not priced: return None
    if len(priced) < len(items): return False
    for i in items:
        q, u = i.get("qty"), i.get("unit_price")
        if q and u and not near(q * u, i["price"]) and not .5 <= i["price"] / (q * u) <= 1.25: return False   # some tables have a discount or tax per line
    total, tax, disc = v.get("TOTAL"), v.get("TAX") or 0, v.get("DISCOUNT") or 0
    goals = [x for x in (v.get("SUBTOTAL"), total, None if total is None else total - tax + disc) if x is not None]
    return any(near(sum(i["price"] for i in items), g) for g in goals) if goals else None


def review(v, prov, segs, items=()):
    """Reasons a person should check this result. Empty means none were found, not that it is certainly right."""
    why = []
    if (prov or "").lower() not in VERIFIED: why.append("provider_not_verified")
    if v.get("AMOUNT") is None and v.get("TOTAL") is None: why.append("amount_missing")
    if adds_up(v) is False: why.append("amounts_do_not_add_up")
    if check_items(items, v) is False: why.append("items_do_not_add_up")
    if not v.get("REFERENCE"): why.append("reference_missing")
    if not v.get("RECEIVER") and not v.get("MERCHANT"): why.append("receiver_missing")
    why += [f"{f}_incomplete" for f in incomplete(segs)]
    m = re.match(r"\d{5}(20\d\d)(\d\d)(\d\d)\d{6}", v.get("REFERENCE") or "")   # BCA references contain the date
    if prov == "BCA" and m and v.get("DATE") and "-".join(m.groups()) != v["DATE"][:10]: why.append("reference_date_mismatch")
    return why


def extract(img_bgr, use="both"):
    t0 = time.time(); segs = read_segments(img_bgr); t1 = time.time()
    v, items = extract_segments(segs, use); g = v.get
    prov = rules.provider(segs); why = review(v, prov, segs, items)
    party = lambda w: {"name": g(w), "account": g(w + "_ACCOUNT"), "bank": g(w + "_BANK")}
    return {"provider": prov, "currency": "IDR" if any(rules.MONEY_IN.search(s.text) for s in segs) else None,
            "amount": g("AMOUNT"), "fee": g("FEE"), "subtotal": g("SUBTOTAL"), "discount": g("DISCOUNT"), "tax": g("TAX"), "total": g("TOTAL"), "date": g("DATE"), "reference": g("REFERENCE"),
            "receiver": party("RECEIVER"), "sender": party("SENDER"), "merchant": g("MERCHANT"), "items": items,
            "checks": {"amount_plus_fee_equals_total": adds_up(v), "items_add_up": check_items(items, v)},
            "needs_review": bool(why), "review_reasons": why,
            "engine": "model+rules" if use == "both" and tagger() else use if use != "both" else "rules",
            "ms": {"ocr": round(1000 * (t1 - t0)), "extract": round(1000 * (time.time() - t1))}}
