"""Turn raw OCR strings into clean values."""
import re

MONTHS = {m: i + 1 for i, ms in enumerate(
    ["jan", "feb", "mar", "apr", "may mei", "jun", "jul", "aug agu agt", "sep", "oct okt", "nov", "dec des"])
    for m in ms.split()}


def amount(s):
    """'IDR 50,000.00' / 'Rp50.000' / 'Rp 50.000,00' -> 50000"""
    if not s: return None
    s = re.sub(r"(?i)idr|rp\.?", " ", s)
    if re.fullmatch(r"[\s\doOlISB.,+\-]+", s): s = s.translate(str.maketrans("oOlISB", "001158"))
    m = re.search(r"\d[\d.,]*", s.replace(" ", ""))
    if not m: return None
    d = m.group().rstrip(".,")
    c = re.search(r"[.,](\d{1,2})$", d)
    whole = re.sub(r"\D", "", d[:c.start()] if c else d)
    if not whole: return None
    cents = int(c.group(1).ljust(2, "0")) if c else 0
    return int(whole) + cents / 100 if cents else int(whole)


def quantity(s):
    """'2' / '2,00' / '2x' / '10 pcs' -> 2 / 2 / 2 / 10; '1,5' -> 1.5"""
    m = re.search(r"(\d+)(?:[.,](\d+))?", (s or "").replace(" ", ""))
    if not m or len(m[1]) > 5: return None
    if m[2] and len(m[2]) == 3 and set(m[2]) != {"0"}: return int(m[1] + m[2])      # 1.250
    if m[2] and len(m[2]) == 3 and "." in m[0]: return int(m[1]) * 1000 if len(m[1]) < 3 else None
    v = float(f"{m[1]}.{m[2] or 0}")
    return int(v) if v == int(v) else v


def date(s):
    """-> 'YYYY-MM-DDTHH:MM:SS' or 'YYYY-MM-DD'"""
    if not s: return None
    y = mo = d = None
    if m := re.search(r"(20\d\d)[-/](\d{1,2})[-/](\d{1,2})", s): y, mo, d = map(int, m.groups())
    elif m := re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](20\d\d|\d\d)(?!\d)", s): d, mo, y = map(int, m.groups())
    elif m := re.search(r"(\d{1,2})\s*([A-Za-z]{3})[a-z]*\.?\s*(20\d\d)", s):
        d, mo, y = int(m[1]), MONTHS.get(m[2].lower()), int(m[3])
    if not (y and mo and d) or mo > 12 or d > 31: return None
    y += 2000 if y < 100 else 0
    out = f"{y:04}-{mo:02}-{d:02}"
    t = re.search(r"([01]?\d|2[0-3])[:.]([0-5]\d)(?:[:.]([0-5]\d))?(?=\D|$)", s[m.end():])
    if t: out += f"T{int(t[1]):02}:{t[2]}" + (f":{t[3]}" if t[3] else "")
    return out


def account(s):
    """Keep digits and masks; '123-4**_ **56' -> '1234****56'. The number of mask stars varies with OCR, so it is fixed at 4."""
    s = re.sub(r"[xX•·●]", "*", s or "")
    s = re.sub(r"[^\d*]", "", s)
    s = re.sub(r"^\*{1,2}(?=\d{8})", "", s)      # a separator bullet, not a mask
    s = re.sub(r"\*{3,}", "****", s)
    if re.fullmatch(r"\d{2,4}", s): s = "****" + s   # too short for a real account: the mask was not read
    return s if re.search(r"\d", s) else None


def bank(s):
    """'BankMandiri' -> 'Bank Mandiri'"""
    s = name(s)
    return re.sub(r"^(Bank|BANK)(?=[A-Z])", r"\1 ", s) if s else None


def reference(s):
    s = re.sub(r"(?i)^\W*(?:no\.?\s*)?ref(?:erensi|erence)?\.?\s*(?:id|no\.?)?[\s.:]*(?=\w*\d)", "", s or "")   # printed label stuck to the number
    return re.sub(r"[^0-9A-Za-z\-]", "", s or "").strip("-") or None


def name(s):
    return re.sub(r"\s+", " ", s or "").strip(" -:•·,") or None


def key(s):
    """Loose comparison key, used only for scoring."""
    return re.sub(r"[^0-9a-z*]", "", str(s).lower())
