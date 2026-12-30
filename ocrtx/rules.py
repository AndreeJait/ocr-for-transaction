"""Baseline: find values by their printed label. Also used to fill gaps left by the model."""
import re
from . import normalize as N
from .schema import reading_order

MONEY = re.compile(r"(?i)^[-+]?\s*(?:idr|rp\.?)\s*[\doOlSB.,]+$")
MONEY_IN = re.compile(r"(?i)(?:idr|rp\.?)\s*[\dlSB][\doOlSB.,]*")
DATE = re.compile(r"(?i)(\d{1,2}\s*[a-z]{3,9}\.?\s*20\d\d|20\d\d-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{2,4})")
ACC = re.compile(r"[\d*•·xX][\d*•·xX\s\-_.~]{3,}\d")
# order matters: first match wins
KEYS = [(f, re.compile(r"(?i)^(?:%s)(?![a-z])\s*:?\s*" % p)) for f, p in [
    ("FEE", r"admin fee|biaya admin|biaya transaksi|biaya transfer|biaya layanan|admin bank|transaction fee|biaya(?! \w)|fee(?! \w)"),
    ("SKIP", r"total tagihan|subtotal|sub total|total qty|total item|note\(s\)|npwp"),
    ("TOTAL", r"total payment|total pembayaran|total transaksi|total bayar|grand total|total"),
    ("AMOUNT", r"transfer amount|pay amount|nominal transfer|nominal transaksi|nominal tujuan|jumlah transfer|nominal|amount|jumlah"),
    ("RECEIVER_ACCOUNT", r"beneficiary account|bca virtual account no\.?|nomor tujuan|nomor rekening|no\.? rekening tujuan|rekening tujuan|no\.? rekening|phone no\.?|akun dana|akun bank"),
    ("RECEIVER_BANK", r"bank tujuan|nama bank|beneficiary bank"),
    ("RECEIVER", r"beneficiary name|nama tujuan|nama penerima|dikirim ke|ditransfer ke|name|nama"),
    ("MERCHANT", r"product name|nama produk|merchant|pembayaran ke"),
    ("REFERENCE", r"reference no\.?|no\.? referensi|nomor referensi|no\.? ref\.?|ref id\.?|id transaksi|transaction id|kode transaksi|rrn"),
    ("DATE", r"tanggal|date"),
    ("TIME", r"waktu|jam|time"),
    ("SEC_RECEIVER", r"penerima|tujuan|beneficiary|detail penerima|ke rekening|ke"),
    ("SEC_SENDER", r"source of fund|sumber dana|rekening sumber|dari rekening|dari|pengirim"),
    ("SKIP", r"transaction type|jenis transaksi|transfer currency|source currency|remarks|catatan|berita|keterangan|metode \w+|tujuan transaksi|tipe transaksi|pesan|status|order id|detail \w+|payment method|biz id"),
]]
BANK = re.compile(r"(?i)\b(bank [a-z ]+|bca|bni|bri|dana|ovo|gopay|mandiri|seabank)\b")

PROVIDERS = {  # strong signals first, weak brand word last
    "BCA": [r"pt\.? bank central asia", r"menara bca", r"\bmybca\b", r"bca virtual account no", r"^bca$"],
    "Mandiri": [r"\blivin", r"bank mandiri \(persero\)", r"^mandiri$"],
    "BRI": [r"\bbrimo\b", r"pt\.? ?bank rakyat indonesia", r"^bank bri$"],
    "BNI": [r"\bwondr\b", r"\bbiz id\b", r"bank negara indonesia \(persero\)", r"^bni$"],
    "GoPay": [r"^gopay$", r"gopay saldo", r"\bgojek\b"],
    "OVO": [r"^ovo$", r"ovo cash", r"\bovo id\b"],
    "DANA": [r"^d?dana$", r"\b(id dana|dana id)\b", r"saldo dana", r"bagikan bukti transaksi"],
}


def provider(segs):
    """Which app or bank issued the document (not the receiving bank)."""
    if not segs: return None
    top = min(s.box[1] for s in segs); H = max(s.box[3] for s in segs) - top or 1
    score = {}
    for name, pats in PROVIDERS.items():
        for i, p in enumerate(pats):
            for s in segs:
                if re.search(p, s.text.strip(), re.I):
                    exact = p.startswith("^")
                    if exact and (s.box[1] - top) / H > .2: continue   # brand word lower down = receiver bank
                    score[name] = score.get(name, 0) + (2 if exact else 3)
                    break
    return max(score, key=score.get) if score else None


def _key(text):
    for f, rx in KEYS:
        if m := rx.match(text.strip()):
            return f, text.strip()[m.end():]
    return None, text


def extract(segs):
    rows = reading_order(segs)
    out, dates = {}, []
    put = lambda f, v: v and v.strip() and out.setdefault(f, v.strip())
    if not rows: return out
    W = max(s.box[2] for s in segs)
    section = None
    for i, row in enumerate(rows):
        f, rest = _key(row[0].text)
        vals = [rest] if rest and f and len(row) == 1 else [s.text for s in row[1:]]
        one_line = " ".join(s.text for s in row)
        if len(row) == 1:
            t = row[0].text
            if m := re.search(r"(?i)(?:ref id|no\.? ref\.?)\s*:?\s*([0-9A-Za-z]{8,})", t): put("REFERENCE", m[1])
            if m := re.match(r"(?i)kirim uang\s+(rp\s*[\d.,]+)\s+ke\s+(.+?)(?:\s+-\s+(\w[\w ]*?)?\s*([•*·\d][\d•*· ]+))?$", t):
                put("AMOUNT", m[1]); put("RECEIVER", m[2]); put("RECEIVER_BANK", m[3] or ""); put("RECEIVER_ACCOUNT", m[4] or "")
            if m := re.match(r"(?i)ditransfer ke (.+)", t): put("RECEIVER", m[1])
        if m := re.search(r"(?i)e-?wallet\s*-\s*(.+)", one_line): put("MERCHANT", m[1])
        if m := DATE.search(one_line): dates.append(one_line[m.start():])
        if f in ("SEC_RECEIVER", "SEC_SENDER"):
            who = f[4:]
            if not vals:                       # block below the heading
                section = who; continue
            block = vals + _cont(rows, i, row)
            for v in block:
                if ACC.search(v): put(who + "_ACCOUNT", ACC.search(v).group())
                elif BANK.fullmatch(v): put(who + "_BANK", v)
                elif not MONEY.match(v): put(who, v)
            continue
        if f == "SKIP": section = None; continue
        if f:
            if f != "RECEIVER_BANK": section = None
            below = False
            if not vals and i + 1 < len(rows) and not _key(rows[i + 1][0].text)[0]:
                vals = [s.text for s in rows[i + 1]]; below = True
            if f in ("FEE", "TOTAL", "AMOUNT"):
                m = next((MONEY_IN.search(v) for v in vals if MONEY_IN.search(v)), None)
                if m: put(f, m.group())
            elif f == "TIME" and dates and vals: dates[0] += " " + vals[0]
            elif f == "DATE" or f == "TIME": pass
            elif vals:
                cont = _cont(rows, i, row) if not below and f in ("REFERENCE", "RECEIVER", "MERCHANT") else []
                put(f, " ".join(vals + cont))
            continue
        if section:
            t = one_line
            a = ACC.search(re.sub(r"^.*?\s[•\-_*]\s+", "", t))
            if a: put(section + "_ACCOUNT", a.group())
            if b := BANK.search(t.split("-")[0].split("•")[0]): 
                if a or BANK.fullmatch(t.strip()): put(section + "_BANK", b.group())
            if not a and section not in out and not BANK.fullmatch(t.strip()) and len(t) > 3: put(section, t)
    # biggest money line near the top is the headline
    heads = [s for s in segs if MONEY.match(s.text.strip())]
    if heads and "AMOUNT" not in out and "TOTAL" not in out:
        put("AMOUNT", max(heads, key=lambda s: s.h).text)
    if dates: out["DATE"] = max(dates[:2], key=lambda d: len(N.date(d) or ""))
    return out


def _cont(rows, i, row):
    """Wrapped value: following rows with a single right-hand segment and no label."""
    out, x_label = [], row[0].box[2]
    for r in rows[i + 1:i + 4]:
        if len(r) == 1 and r[0].box[0] > x_label and not _key(r[0].text)[0] and \
           r[0].box[1] - row[0].box[3] < 3.0 * row[0].h * (len(out) + 1) and not MONEY.match(r[0].text):
            out.append(r[0].text)
        else: break
    return out
