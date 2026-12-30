"""Fake transaction documents: labelled words + positions, and optional plain images.

Layout wording follows labels commonly printed by each provider. Every name, account,
amount and reference is random. Images are plain and carry a SAMPLE mark; they are for
testing OCR and must not look like a real bank document.
"""
import random, string
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from .schema import Seg, split_words

FIRST = "Budi Siti Agus Dewi Rizky Putri Andi Sri Dian Eko Rina Yusuf Maria Hendra Ayu Fajar Nur Wahyu Indah Bayu Lestari Arif Yohanes Kevin Mega Ratna Dimas Intan Teguh Wulan Galih Citra Made Ketut Ujang Asep Tono Novi Lia Ferry".split()
LAST = "Santoso Wijaya Saputra Lestari Hidayat Pratama Nugroho Siregar Simanjuntak Harahap Kusuma Setiawan Rahayu Gunawan Permata Wibowo Halim Tanjung Nasution Suryani Maulana Ramadhan Hutapea Sitorus Utami Purnomo Anggraini Kurniawan Tarigan Oktavia".split()
SHOP = "Warung Toko Kedai Kopi Depot Apotek Laundry Bengkel Klinik Butik Resto Bakso Ayam Mie Salon".split()
SHOP2 = "Sejahtera Makmur Bahagia Nusantara Sari Rasa Jaya Abadi Barokah Sentosa Mandala Cahaya Pelita Senja Pagi Kita Bersama".split()
BRANDS = ["TOKOPEDIA", "SHOPEE", "PLN PREPAID", "TELKOMSEL", "INDIHOME", "GRAB", "TRAVELOKA", "BPJS KESEHATAN", "BLIBLI", "Google Play", "MR DIY"]
BANKS = ["BCA", "Bank Mandiri", "BANK BRI", "BNI", "SeaBank", "Bank Jago", "BSI", "CIMB Niaga", "Permata", "Bank Negara Indonesia", "Bank Rakyat Indonesia", "BANK BCA", "Danamon"]
FOOD = "Nasi Goreng|Ayam Penyet|Es Teh Manis|Kopi Susu|Mie Ayam|Sate Ayam|Air Mineral|Roti Bakar|Bakso Urat|Jus Alpukat|Teh Botol|Beras 5kg|Gula Pasir|Minyak Goreng 1L|Sabun Mandi|Indomie Goreng|Telur 1kg|Kabel USB|Baterai AA|Jasa Desain Logo|Hosting 1 Tahun|Kertas A4|Tinta Printer|Kaos Polos|Service AC".split("|")
MON_ID = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
MON_EN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FULL_ID = "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf"]


@lru_cache(None)
def font(i, size):
    for p in FONTS[i:] + FONTS[:i]:
        try: return ImageFont.truetype(p, size)
        except OSError: pass
    return ImageFont.load_default(size)


class Doc:
    def __init__(s, r):
        s.r, s.f = r, r.randrange(3)
        s.W = r.randint(460, 720); s.M = r.randint(18, 60); s.y = r.randint(30, 160)
        s.base = r.randint(15, 21); s.gap = r.uniform(1.4, 3.0)
        s.lines, s.provider, s.meta = [], None, {}

    def put(s, pieces, x="l", size=None, y=None):
        """pieces: str or [(text, field|None)]"""
        if isinstance(pieces, str): pieces = [(pieces, None)]
        pieces = [(str(t), f) for t, f in pieces if str(t)]
        size = size or s.base; text = " ".join(t for t, _ in pieces)
        w = font(s.f, size).getlength(text)
        x0 = {"l": s.M, "c": (s.W - w) / 2, "r": s.W - s.M - w}.get(x, x)
        yy = s.y if y is None else y
        s.lines.append((pieces, (x0, yy, x0 + w, yy + size * 1.25), size))

    def nl(s, k=1.0): s.y += s.base * s.gap * k

    def center(s, p, size=None): s.put(p, "c", size); s.y += (size or s.base) * s.r.uniform(1.4, 2.2)
    def left(s, p, size=None): s.put(p, "l", size); s.y += (size or s.base) * s.r.uniform(1.4, 1.9)

    def kv(s, k, v, field=None):
        """Label left, value right; long values wrap like real slips."""
        s.put(k)
        ps = v if isinstance(v, list) else [(v, field)]
        toks = [(w, f) for t, f in ps for w in str(t).split()]
        maxw = (s.W - 2 * s.M) * s.r.uniform(.45, .6); fo = font(s.f, s.base)
        rows, cur = [], []
        for w, f in toks:
            while fo.getlength(w) > maxw:
                n = max(4, int(len(w) * maxw / fo.getlength(w)))
                if cur: rows.append(cur); cur = []
                rows.append([(w[:n], f)]); w = w[n:]
            if cur and fo.getlength(" ".join(a for a, _ in cur) + " " + w) > maxw: rows.append(cur); cur = []
            if w: cur.append((w, f))
        if cur: rows.append(cur)
        for i, row in enumerate(rows):
            if i: s.y += s.base * 1.35
            s.put(row, "r")
        s.nl()

    def stack(s, k, v, field=None):
        s.left(k); s.left(v if isinstance(v, list) else [(v, field)]); s.nl(.4)


# ---------- random values ----------
def person(r):
    n = " ".join([r.choice(FIRST)] + r.sample(LAST, r.choice([0, 1, 1, 1, 2])))
    k = r.random()
    if k < .55: return n.upper()
    if k < .62: return " ".join(w[0] + "x" * (len(w) - 1) for w in n.split())
    if k < .69: return " ".join(w[:2] + "***" + w[-1] for w in n.split()).upper()
    if k < .74: return n.lower().replace(" ", "")
    return n
def shop(r):
    if r.random() < .3: return r.choice(BRANDS)
    n = f"{r.choice(SHOP)} {r.choice(SHOP2)}" + (f" {r.choice(LAST)}" if r.random() < .3 else "")
    return n.upper() if r.random() < .5 else n
def digits(r, n): return "".join(r.choices(string.digits, k=n))
def acct(r, mask=None):
    d = digits(r, r.choice([10, 10, 12, 13, 15, 16])); k = r.random() if mask is None else (0 if mask else 1)
    if k < .3: return r.choice(["*", "•", "*"]) * r.randint(4, 9) + d[-r.choice([3, 4]):]
    if k < .4: return f"{d[:4]} **** **** {d[-3:]}"
    if k < .5: return f"{d[:3]} - {d[3]}** - **{d[-2:]}"
    if k < .65: return f"{d[:3]} - {d[3:6]} - {d[6:10]}"
    if k < .75: return " ".join(d[i:i + 4] for i in range(0, len(d), 4))
    return d
def phone(r):
    p = "08" + digits(r, r.choice([9, 10]))
    return r.choice([p, f"{p[:4]} - {p[4:8]} - {p[8:]}", p[:4] + "••••" + p[-4:]])
def price(r):
    k = r.random()
    if k < .5: return r.randint(1, 400) * 500
    if k < .85: return r.randint(1, 500) * 10000
    return r.randint(1000, 90_000_000)
def money(v, st):
    c = f"{v:,}"; d = c.replace(",", ".")
    return {"idr": f"IDR {c}.00", "rp": f"Rp{d}", "rps": f"Rp {d}", "rpd": f"Rp. {d}", "rpc": f"Rp{d},00", "bare": d, "barec": c, "idrs": f"IDR {c}"}[st]
def stamp(r):
    return r.randint(2021, 2027), r.randint(1, 12), r.randint(1, 28), r.randint(0, 23), r.randint(0, 59), r.randint(0, 59)
def dtext(r, t, time=True):
    y, m, d, H, M, S = t; dd = r.choice([f"{d:02}", str(d)])
    s = r.choice([f"{dd} {MON_ID[m-1]} {y}", f"{dd} {MON_EN[m-1]} {y}", f"{dd} {FULL_ID[m-1]} {y}", f"{y}-{m:02}-{d:02}", f"{d:02}/{m:02}/{y}"])
    if time: s += r.choice([" ", ", ", " - ", " • ", " | "]) + r.choice([f"{H:02}:{M:02}:{S:02}", f"{H:02}:{M:02}"]) + r.choice(["", " WIB"])
    return s
def refno(r, t):
    y, m, d, H, M, S = t; ts = f"{y}{m:02}{d:02}{H:02}{M:02}{S:02}"
    al = string.ascii_uppercase + string.digits
    return r.choice([digits(r, 12), ts + digits(r, r.randint(4, 16)), digits(r, 5) + ts + digits(r, 4) + "".join(r.choices(string.ascii_uppercase, k=3)) + digits(r, 10),
                     "".join(r.choices(al, k=r.randint(12, 24))), "-".join("".join(r.choices("0123456789abcdef", k=k)) for k in (8, 4, 4, 4, 12))])
def common(r, d, styles):
    st = r.choice(styles); a = price(r); fee = r.choice([0, 0, 1000, 1500, 2500, 6500])
    t = stamp(r); return st, a, fee, t


# ---------- providers ----------
def bca(d, r):
    st, a, fee, t = common(r, d, ["idr", "idr", "rpc", "rp"]); en = r.random() < .6
    L = lambda e, i: e if en else i
    d.center("BCA", d.base + 14)
    kind = r.choice(["acct", "acct", "va", "wallet", "bank", "qris"])
    d.center(L("Transfer Successful" if kind in ("acct", "va", "bank") else "Payment Successful", r.choice(["Transfer Berhasil", "Pembayaran Berhasil", "Transaksi Berhasil"])), d.base + 5)
    d.center([(dtext(r, t), "DATE")]); d.center([(money(a, st), "AMOUNT")], d.base + r.randint(6, 14)); d.nl(.6)
    src = lambda: d.kv(L("Source of Fund", "Sumber Dana"), acct(r, r.random() < .8), "SENDER_ACCOUNT")
    fees = lambda: (d.kv(L("Admin Fee", r.choice(["Biaya Admin", "Biaya"])), money(fee, st), "FEE"), d.kv(L("Total Payment", r.choice(["Total Bayar", "Total Pembayaran"])), money(a + fee, st), "TOTAL"))
    if kind in ("acct", "bank"):
        d.kv(L("Beneficiary Name", "Nama Penerima"), person(r), "RECEIVER")
        d.kv(L("Beneficiary Account", r.choice(["Rekening Tujuan", "No. Rekening Tujuan"])), acct(r, False), "RECEIVER_ACCOUNT")
        if kind == "bank": d.kv(L("Beneficiary Bank", "Bank Tujuan"), r.choice(BANKS), "RECEIVER_BANK")
        d.kv(L("Transaction Type", "Jenis Transaksi"), L("Transfer to BCA Account", "Transfer ke Rekening BCA") if kind == "acct" else L("Transfer to Other Bank", "Transfer Antar Bank"))
        if r.random() < .7: d.kv(L("Transfer Currency", "Mata Uang Tujuan"), "IDR - Indonesian Rupiah")
        src()
        if r.random() < .7: d.kv(L("Source Currency", "Mata Uang Sumber"), "IDR - Indonesian Rupiah")
        d.kv(L("Transfer Amount", r.choice(["Nominal", "Nominal Tujuan"])), money(a, st), "AMOUNT")
        if kind == "bank": fees()
        d.kv(L("Remarks", "Berita"), r.choice(["", "", "bayar kos", "makan siang", "-"]))
    elif kind == "va":
        d.kv(L("BCA Virtual Account No.", "No. BCA Virtual Account"), digits(r, 16), "RECEIVER_ACCOUNT"); d.kv(L("Name", "Nama"), person(r), "RECEIVER")
        d.kv(L("Product Name", "Nama Produk"), shop(r), "MERCHANT"); src(); d.kv(L("Pay Amount", "Total Tagihan"), money(a, st), "AMOUNT"); fees()
        d.kv(L("Transaction Type", "Jenis Transaksi"), "Transfer to BCA Virtual Account")
    elif kind == "wallet":
        w = r.choice(["GOPAY", "OVO", "DANA", "SHOPEEPAY"])
        d.kv(L("Transaction Type", "Jenis Transaksi"), [("e-Wallet -", None), (w + " TOPUP", "MERCHANT")]); src(); d.kv(L("Name", "Nama"), person(r), "RECEIVER")
        d.kv(L("Phone No.", "No. HP"), phone(r), "RECEIVER_ACCOUNT"); d.kv(L("Amount", "Nominal"), money(a, st), "AMOUNT"); fees()
    else:
        d.kv(L("Transaction Type", "Jenis Transaksi"), "QRIS"); d.kv(L("Payment to", "Pembayaran ke"), shop(r), "MERCHANT"); src()
    d.kv(L("Reference No.", "No. Referensi"), refno(r, t), "REFERENCE")
    if r.random() < .6:
        for x in ["Note(s)", "Fees are VAT inclusive (If any)", "PT BANK CENTRAL ASIA TBK.", "MENARA BCA - CENTRAL JAKARTA", "NPWP: " + digits(r, 16)]: d.left(x, d.base - 2)

def mandiri(d, r):
    st, a, fee, t = common(r, d, ["rps", "rps", "rpd"]); ref = refno(r, t); qr = r.random() < .3
    if r.random() < .85: d.left("livin'", d.base + 12); d.left("by mandiri", d.base - 3)
    d.left(r.choice(["Transfer", "Transfer Rupiah"]) if not qr else "QR Bayar"); d.left("Transfer Berhasil!" if not qr else "Pembayaran Berhasil!", d.base + 5)
    inline = r.random() < .5
    d.left([(dtext(r, t), "DATE")] + ([(r.choice(["- No. Ref.", "• No. Ref"]), None), (ref, "REFERENCE")] if inline else []), d.base - 3); d.nl(.5)
    d.left("Penerima"); d.left([(shop(r) if qr else person(r), "MERCHANT" if qr else "RECEIVER")], d.base + 2)
    if not qr: d.left([(r.choice(BANKS), "RECEIVER_BANK"), ("-", None), (acct(r), "RECEIVER_ACCOUNT")], d.base - 2)
    else: d.left(r.choice(["Jakarta Selatan", "Bandung", "Surabaya", "Medan"]), d.base - 2)
    d.nl(.5); d.left("Detail Transaksi")
    show = fee or r.random() < .5
    if show: d.kv(r.choice(["Nominal Transfer", "Nominal Transaksi"]) if not qr else "Total Pembayaran", money(a, st), "AMOUNT")
    d.kv("Metode Transfer", r.choice(["BI Fast", "Sesama Bank Mandiri", "Transfer Online"]))
    if not inline: d.kv(r.choice(["No. Referensi", "No. Referensi BI Fast"]), ref, "REFERENCE")
    if r.random() < .6: d.kv("Tujuan Transaksi", "Lainnya")
    if show: d.kv("Biaya Transaksi", money(fee, st), "FEE")
    d.kv("Total Transaksi", money(a + fee, st), "TOTAL")
    d.nl(.4); d.left("Rekening Sumber" if not qr else "Sumber Dana"); d.left([(person(r), "SENDER")], d.base + 2); d.left([("Bank Mandiri", "SENDER_BANK"), ("-", None), (acct(r, True), "SENDER_ACCOUNT")], d.base - 2)
    if r.random() < .5: d.nl(.4); d.left("Keterangan Transaksi"); d.left(r.choice(["-", "uang makan", "sewa rumah"]))

def bri(d, r):
    st, a, fee, t = common(r, d, ["rp", "rp", "rps"])
    if r.random() < .55:
        d.center("BRImo", d.base + 10); d.center("Transaksi Berhasil", d.base + 3)
        d.kv("Tanggal", dtext(r, t), "DATE"); d.kv("Nomor Referensi", digits(r, 12), "REFERENCE"); d.nl(.5)
        d.kv("Sumber Dana", [(person(r), "SENDER"), (acct(r, True), "SENDER_ACCOUNT")]); d.kv("Jenis Transaksi", "Transfer Bank BRI")
        d.kv("Bank Tujuan", r.choice(BANKS), "RECEIVER_BANK"); d.kv("Nomor Tujuan", acct(r, False), "RECEIVER_ACCOUNT"); d.kv("Nama Tujuan", person(r), "RECEIVER")
        d.kv(r.choice(["Keterangan", "Catatan"]), r.choice(["-", "", "bayar utang"])); d.nl(.4)
        d.kv("Nominal", money(a, st), "AMOUNT"); d.kv("Biaya Admin", money(fee, st), "FEE"); d.nl(.4); d.kv("Total", money(a + fee, st), "TOTAL")
        if r.random() < .6: d.center("© 2025 PT. Bank Rakyat Indonesia (Persero), Tbk.", d.base - 4)
    else:
        if r.random() < .6: d.center("BRImo")
        d.center("Transaksi Berhasil", d.base + 4); d.center([(dtext(r, t), "DATE")], d.base - 2); d.center("Total Transaksi"); d.center([(money(a + fee, st), "TOTAL")], d.base + 9)
        d.kv("No. Ref", digits(r, 12), "REFERENCE")
        for h, w in (("Sumber Dana", "SENDER"), ("Tujuan", "RECEIVER")):
            d.left(h); x = d.M + d.r.choice([0, 55]); n = person(r)
            if x > d.M: d.put("".join(q[0] for q in n.split())[:2].upper(), d.M + 8)
            d.put([(n, w)], x); d.y += d.base * 1.6; d.put([(r.choice(BANKS) if w == "RECEIVER" else "BANK BRI", w + "_BANK")], x); d.y += d.base * 1.6
            d.put([(acct(r, w == "SENDER"), w + "_ACCOUNT")], x); d.y += d.base * 2.2
        d.kv("Jenis Transaksi", "Transfer Bank BRI"); d.kv("Catatan", "-"); d.kv("Nominal", money(a, st), "AMOUNT"); d.kv("Biaya Admin", money(fee, st), "FEE")

def bni(d, r):
    st, a, fee, t = common(r, d, ["rp", "rps"]); ref = refno(r, t)
    d.left("wondr", d.base + 10); d.left("by BNI", d.base - 3); d.left(r.choice(["Transfer berhasil", "Top-up berhasil", "Pembayaran berhasil"]), d.base + 3)
    d.left([(money(a, st), "AMOUNT")], d.base + 10)
    if r.random() < .5: d.left([(dtext(r, t), "DATE"), ("• Ref ID:", None), (ref, "REFERENCE")], d.base - 4)
    else: d.left([(dtext(r, t), "DATE")], d.base - 3); d.left([("Ref ID:", None), (ref, "REFERENCE")], d.base - 3)
    for h, w in (("Penerima", "RECEIVER"), (r.choice(["Sumber dana", "Sumber Dana"]), "SENDER")):
        d.nl(.4); d.left(h); d.left([(person(r), w)], d.base + 2)
        d.left([(r.choice(BANKS) if w == "RECEIVER" else "BNI", w + "_BANK"), ("•", None), (acct(r, w == "SENDER" or None), w + "_ACCOUNT")], d.base - 2)
    d.nl(.4); d.left(r.choice(["Detail transfer", "Detail top-up"])); d.kv("Nominal", money(a, st), "AMOUNT")
    if r.random() < .5: d.kv("Metode transfer", r.choice(["BI-FAST", "Online"]))
    d.kv("Biaya transaksi", money(fee, st), "FEE")
    if r.random() < .4: d.kv("BIZ ID", refno(r, t))
    d.kv("Total", money(a + fee, st), "TOTAL")

def gopay(d, r):
    st, a, fee, t = common(r, d, ["rp"]); pay = r.random() < .5; who = shop(r) if pay else person(r); en = r.random() < .25
    if r.random() < .6: d.center("gopay", d.base + 4)
    d.center([(money(a + fee, st), "TOTAL")], d.base + 9)
    if pay: d.center([(who, "MERCHANT")])
    else: d.center([("Ditransfer ke", None), (who, "RECEIVER")]); d.center([(r.choice(BANKS), "RECEIVER_BANK"), (r.choice(["", "-"]), None), (acct(r), "RECEIVER_ACCOUNT")], d.base - 2)
    d.nl(.4); d.left("Transaction details" if en else "Rincian transaksi", d.base + 1)
    d.kv("Status", "Completed" if en else "Selesai"); d.kv("Payment method" if en else "Metode pembayaran", "GoPay Saldo")
    y, m, dd, H, M, _ = t
    d.kv("Time" if en else "Waktu", f"{H:02}:{M:02}", "DATE"); d.kv("Date" if en else "Tanggal", dtext(r, t, False), "DATE")
    d.kv("Transaction ID" if en else "ID transaksi", refno(r, t), "REFERENCE")
    if r.random() < .4: d.kv("Order ID", refno(r, t))
    d.nl(.4); d.kv("Amount" if en else "Jumlah", money(a, st), "AMOUNT")
    if fee: d.kv("Admin fee" if en else r.choice(["Biaya admin", "Biaya transfer"]), money(fee, st), "FEE")
    d.kv("Total", money(a + fee, st), "TOTAL")

def ovo(d, r):
    st, a, fee, t = common(r, d, ["rp", "rps"]); k = r.random()
    if k < .35:
        d.center("OVO", d.base + 8); d.center("Berhasil", d.base + 3); d.center([(dtext(r, t), "DATE")]); d.center([(money(a, st), "AMOUNT")], d.base + 10)
        for h, w in (("Dari", "SENDER"), (r.choice(["Penerima", "Ke"]), "RECEIVER")):
            d.left(h); x = d.M + r.choice([0, 55]); d.put([(person(r), w)], x); d.y += d.base * 1.6
            d.put([("OVO" if w == "SENDER" else r.choice(BANKS), w + "_BANK"), ("-", None), (phone(r) if w == "SENDER" else acct(r), w + "_ACCOUNT")], x); d.y += d.base * 2.3
        if r.random() < .5: d.kv("No. Referensi", refno(r, t), "REFERENCE")
        return
    pay = k > .7
    if r.random() < .5: d.center("OVO", d.base + 6)
    if pay: d.center("Pembayaran Berhasil", d.base + 1)
    d.center([(shop(r), "MERCHANT")] if pay else [(person(r), "RECEIVER")], d.base + 3)
    if not pay:
        d.center([(r.choice(BANKS), "RECEIVER_BANK"), ("-", None), (acct(r), "RECEIVER_ACCOUNT")], d.base - 2); d.kv("Nominal Transfer", money(a, st), "AMOUNT"); d.kv("Biaya Transaksi", money(fee, st), "FEE")
    else: fee = 0; d.kv("Total Transaksi", money(a, st), "TOTAL")
    d.left("Detail Transaksi", d.base + 1); d.kv("OVO Cash Terpakai", money(a + fee, st))
    if pay and r.random() < .5: d.stack("Waktu Transaksi Berhasil", dtext(r, t), "DATE"); d.stack("Kode Transaksi", refno(r, t), "REFERENCE")
    else:
        d.kv("Tanggal", dtext(r, t, False), "DATE"); d.kv("Waktu", f"{t[3]:02}:{t[4]:02}", "DATE"); d.kv("No. Referensi", refno(r, t), "REFERENCE")
    if not pay: d.kv("Nominal Transfer", money(a, st), "AMOUNT"); d.kv("Biaya Transaksi", money(fee, st), "FEE"); d.kv("Total", money(a + fee, st), "TOTAL")

def dana(d, r):
    st, a, fee, t = common(r, d, ["rp"]); send = r.random() < .6; who = person(r); bank = r.choice(BANKS); ac = "••••" + digits(r, 4)
    d.center("DANA", d.base + 12)
    d.put([(dtext(r, t), "DATE")], size=d.base - 3); d.put([(r.choice(["ID DANA", "DANA ID"]), None), (phone(r), "SENDER_ACCOUNT")], "r", d.base - 3); d.nl()
    d.left("Transaksi berhasil!")
    if send: d.left([("Kirim Uang", None), (money(a, st), "AMOUNT"), ("ke", None), (who, "RECEIVER"), ("-", None), (bank, "RECEIVER_BANK"), (ac, "RECEIVER_ACCOUNT")], d.base - 3)
    else: d.left([("Pembayaran ke", None), (shop(r), "MERCHANT")])
    d.left("KIRIM UANG" if send else "PEMBAYARAN", d.base - 4); d.kv("Total Bayar", money(a + fee * send, st), "TOTAL")
    if send and fee: d.kv("Biaya", money(fee, st), "FEE")
    d.kv("Metode Pembayaran", "Saldo DANA")
    if send: d.left("Detail Penerima"); d.kv("Nama", who, "RECEIVER"); d.kv("Akun Bank", [(bank, "RECEIVER_BANK"), (ac, "RECEIVER_ACCOUNT")])
    d.left("Detail Transaksi"); d.kv("ID Transaksi", refno(r, t), "REFERENCE")
    if not send: d.kv("ID Order Merchant", "••••" + digits(r, 4))

def receipt(d, r):
    """Shop receipt or invoice with items."""
    inv = r.random() < .5; st = r.choice(["rps", "rp", "bare", "barec", "idrs"]); t = stamp(r); s = shop(r)
    (d.left if inv else d.center)([(s, "MERCHANT")], d.base + 6)
    (d.left if inv else d.center)(f"Jl. {r.choice(LAST)} No. {r.randint(1, 200)}", d.base - 2)
    if inv:
        d.left(r.choice(["INVOICE", "FAKTUR", "Invoice"]), d.base + 8)
        d.kv(r.choice(["Invoice No.", "No. Invoice", "No. Faktur"]), f"INV/{t[0]}/{t[1]:02}/{digits(r, 4)}", "REFERENCE"); d.kv(r.choice(["Tanggal", "Date"]), dtext(r, t, False), "DATE")
        d.kv(r.choice(["Kepada", "Bill To"]), person(r))
    else: d.kv(r.choice(["No", "Struk No", "Receipt No"]), refno(r, t)[:14], "REFERENCE"); d.kv("Tanggal", dtext(r, t), "DATE")
    tot = 0; layout = r.choice(["table", "two", "inline"])
    if layout == "table":
        d.put("Item"); d.put("Qty", d.W * .55); d.put("Total", "r"); d.nl()
    for n in r.sample(FOOD, r.randint(1, 7)):
        q = r.choice([1, 1, 1, 2, 3, 10]); p = r.randint(2, 300) * 500; tot += p * q
        n = n.upper() if r.random() < .4 else n
        if layout == "table": d.put([(n, "ITEM_NAME")]); d.put([(q, "ITEM_QTY")], d.W * .56); d.put([(money(p * q, st), "ITEM_PRICE")], "r"); d.nl()
        elif layout == "two": d.left([(n, "ITEM_NAME")]); d.put([(q, "ITEM_QTY"), ("x", None), (money(p, st), "ITEM_UNIT_PRICE")], d.M + 20); d.put([(money(p * q, st), "ITEM_PRICE")], "r"); d.nl()
        else: d.put([(q, "ITEM_QTY"), (n, "ITEM_NAME")]); d.put([(money(p * q, st), "ITEM_PRICE")], "r"); d.nl()
    tax = round(tot * .11) if r.random() < .4 else 0
    if tax or r.random() < .4: d.kv(r.choice(["Subtotal", "Sub Total"]), money(tot, st), "SUBTOTAL")
    if tax: d.kv(r.choice(["PPN 11%", "PB1", "Tax"]), money(tax, st), "TAX")
    d.kv(r.choice(["Total", "TOTAL", "Grand Total", "Total Bayar"]), money(tot + tax, st), "TOTAL")
    if not inv: c = (tot // 50000 + 2) * 50000; d.kv(r.choice(["Tunai", "Cash"]), money(c, st)); d.kv(r.choice(["Kembali", "Change"]), money(c - tot - tax, st))
    d.center(r.choice(["Terima kasih", "Thank you"]))


THING = "Kabel Router Switch Kamera Printer Monitor Keyboard Mouse Laptop Meja Kursi Lemari Lampu Kipas Pompa Pipa Semen Cat Keramik Besi Baut Bor Gerinda Helm Sarung Seragam Kaos Jaket Tas Botol Gelas Piring Kompor Wajan Beras Gula Kopi Teh Tepung Minyak Kertas Buku Pulpen Map Amplop Stempel Banner Brosur Baterai Adaptor Panel Sensor Filter Oli Ban Aki Harddisk Memori Tinta".split()
ADJ = "Hitam Putih Merah Besar Kecil Jumbo Mini Premium Standar Original Anti Air Lipat Kayu Plastik Stainless Industri Kantor Rumah Portable Wireless Digital Otomatis Manual".split()
SERVICE = ["Jasa Instalasi", "Jasa Desain", "Biaya Pengiriman", "Jasa Konsultasi", "Sewa Alat", "Biaya Survey", "Jasa Perawatan", "Pelatihan", "Jasa Pembuatan Website", "Jasa Service", "Ongkos Kerja", "Jasa Pemasangan", "Biaya Administrasi"]
EN_ITEM = "Consulting Services|Web Design|Office Chair|Desk Lamp|Wireless Mouse|Software License|Cloud Hosting|Printer Paper|Annual Support|Training Session|Steel Bolts|Cotton T-Shirt|Wooden Table|Coffee Beans|LED Monitor|USB Cable|Storage Box|Graphic Design|Maintenance Fee|Leather Wallet|Glass Vase|Running Shoes|Phone Case|Garden Hose|Paint Brush Set".split("|")
UOM = "pcs unit pc box set kg m roll lembar jam bulan hari paket dus lusin liter each hrs PCS Unit Pcs".split()
HEAD = {"no": ["No", "No.", "NO", "#", "Item"], "sku": ["Kode", "SKU", "Kode Barang", "Item Code", "Part No"],
        "name": ["Deskripsi", "Nama Barang", "Keterangan", "Uraian", "Item", "Description", "Nama Produk", "Barang / Jasa", "Product", "DESCRIPTION"],
        "qty": ["Qty", "QTY", "Jumlah", "Kuantitas", "Quantity", "Banyaknya", "Jml", "Vol"], "uom": ["Satuan", "Unit", "Sat", "UM", "UoM"],
        "unit": ["Harga Satuan", "Harga", "@Harga", "Unit Price", "Price", "Harga/Unit", "Rate", "Net price", "HARGA SATUAN"],
        "disc": ["Disc", "Diskon", "Disc %", "Discount"], "net": ["Net worth", "DPP", "Net Amount"], "vat": ["PPN", "VAT", "VAT [%]", "Tax"],
        "total": ["Total", "Jumlah", "Total Harga", "Amount", "Subtotal", "Line Total", "TOTAL", "Jumlah Harga", "Gross worth"]}
TABLES = ["no name qty unit total", "no name qty unit total", "no name qty uom unit total", "no name qty uom unit total", "name qty unit total", "name qty unit total", "name unit qty total",
          "qty name unit total", "qty uom name unit total", "no sku name qty unit total", "no name unit qty total", "no name qty uom unit disc total", "no name qty total", "no qty name unit total",
          "sku name qty unit total", "no name uom qty unit total", "no name qty uom unit net vat total", "name qty total", "no name total", "no name unit total", "no qty uom name unit total"]


def product(r, en):
    if en: n = r.choice(EN_ITEM) + (r.choice([" - Black", " (Large)", " 24 inch", " x2", " Model A12", " 2026"]) if r.random() < .3 else "")
    elif r.random() < .25: n = r.choice(SERVICE) + r.choice(["", " Jaringan", " Kantor", " 1 Tahun", " AC", " CCTV 4 Titik", " Lantai 2"])
    else: n = " ".join([r.choice(THING)] + r.sample(ADJ, r.choice([0, 1, 1, 2])) + ([r.choice(["2TB", "12V", "24 inch", "5kg", "1L", "A4", "80x80", "7Ah", "No. 8", "3/4", "RB750", "Cat6", "120cm", "10 mm"])] if r.random() < .45 else []))
    return n.upper() if r.random() < .15 else n


def invoice(d, r):
    """A4-style invoice: many column orders, with or without row numbers, wrapped descriptions, tax and discount."""
    en = r.random() < .35; L = lambda a, b: a if en else b
    d.W = r.randint(760, 1350); d.M = r.randint(25, 90); d.base = r.randint(14, 21); d.gap = r.uniform(1.6, 3.2); t = stamp(r); R = d.W - d.M
    cents = r.random() < (.5 if en else .05)
    st = r.choice(["usd", "eu", "dec"]) if cents else r.choice(["bare", "bare", "bare", "barec", "rps", "rp", "rpc", "idrs", "idr"])
    F = {"usd": lambda v: f"${v/100:,.2f}", "dec": lambda v: f"{v/100:,.2f}", "eu": lambda v: f"{v/100:,.2f}".replace(",", " ").replace(".", ",")}.get(st, lambda v: money(v, st))
    S = (lambda v: "Rp " + F(v)) if st in ("bare", "barec") and r.random() < .5 else F           # totals often add the currency
    right = lambda p, x, size=None: d.put(p, x - font(d.f, size or d.base).getlength(" ".join(str(q) for q, _ in p) if isinstance(p, list) else p), size)
    # header
    title, ref = r.choice(["INVOICE", "Invoice", "FAKTUR", "FAKTUR PENJUALAN", "NOTA", "TAX INVOICE"]), r.choice([f"INV/{t[0]}/{t[1]:02}/{digits(r, 4)}", f"INV-{digits(r, r.randint(4, 8))}", digits(r, 8), f"{digits(r, 3)}/INV/{t[0]}"])
    seller = r.choice(["PT ", "CV ", "UD ", "Toko ", ""]) + shop(r)
    if r.random() < .5: right(title, R, d.base + 14)
    elif r.random() < .8: d.center(title, d.base + 12)
    d.left([(seller, "MERCHANT")], d.base + r.randint(2, 10))
    for _ in range(r.randint(1, 3)): d.left(r.choice([f"Jl. {r.choice(LAST)} No. {r.randint(1, 200)}", "Telp. " + phone(r), "Jakarta 1" + digits(r, 4), "NPWP: " + digits(r, 15)]), d.base - 2)
    d.nl(.5); y = d.y; xl = d.W * r.uniform(.52, .66)
    d.left(L(r.choice(["Bill To", "Client:", "Customer"]), r.choice(["Kepada", "Kepada Yth.", "Pelanggan", "Pembeli"]))); d.left(r.choice([person(r), "PT " + shop(r)])); d.left(f"Jl. {r.choice(LAST)} No. {r.randint(1, 99)}", d.base - 2)
    bottom, d.y = d.y, y
    for k, v, f in [(L("Invoice No.", r.choice(["No. Invoice", "No. Faktur", "Nomor"])), ref, "REFERENCE"), (L("Date", "Tanggal"), dtext(r, t, False), "DATE")] + ([(L("Due Date", "Jatuh Tempo"), dtext(r, stamp(r), False), None)] if r.random() < .5 else []):
        if r.random() < .5: d.put([(k, None), (":", None), (v, f)], xl)
        else: d.put(k, xl); right([(v, f)], R)
        d.y += d.base * 1.7
    d.y = max(d.y, bottom) + d.base * r.uniform(.8, 2.5)
    # rows
    cols = r.choice(TABLES).split(); n = r.choice([1, 2, 3, 3, 4, 5, 6, 8, 10, 14, 20]); rows, tot, disc_on = [], 0, "disc" in cols
    qf = r.choice([str, str, str, lambda q: f"{q},00", lambda q: f"{q}.00", lambda q: f"{q}x"])
    for i in range(n):
        q = r.choice([1, 1, 2, 3, 4, 5, 6, 10, 12, 20, 24, 50, 100]); u = r.randint(99, 90000) if cents else r.choice([500, 1000, 2500, 5000, 25000]) * r.randint(1, 400); pc = r.choice([0, 0, 5, 10]) if disc_on else 0
        if not ({"qty"} & set(cols)): q = 1
        a = q * u * (100 - pc) // 100; g = a * 111 // 100 if "vat" in cols else a; tot += g
        rows.append(dict(no=r.choice([f"{i+1}", f"{i+1}."]) if i == 0 else f"{i+1}" + ("." if rows and rows[0]["no"].endswith(".") else ""), sku=r.choice(string.ascii_uppercase) + digits(r, 4), name=product(r, en), qty=qf(q), uom=r.choice(UOM), unit=F(u), disc=f"{pc}%", net=F(a), vat="11%", total=F(g)))
    FIELD = {"name": "ITEM_NAME", "qty": "ITEM_QTY", "unit": "ITEM_UNIT_PRICE", "total": "ITEM_PRICE"}
    head = {c: r.choice(HEAD[c]) for c in cols}; fo = font(d.f, d.base); pad = r.randint(10, 26)
    w = {c: max([fo.getlength(head[c])] + [fo.getlength(q[c]) for q in rows]) + pad for c in cols if c != "name"}
    need = sum(w.values()) + 170
    if need > R - d.M: d.W = int(need + 2 * d.M); R = d.W - d.M
    w["name"] = R - d.M - sum(w[c] for c in cols if c != "name"); x, X = d.M, {}
    for c in cols: X[c] = x; x += w[c]
    al = {c: "r" if c in ("unit", "total", "net", "disc", "vat") else r.choice("lrc") if c in ("qty", "uom") else "l" for c in cols}
    def cell(c, p):
        tw = fo.getlength(" ".join(str(q) for q, _ in p)); d.put(p, {"l": X[c], "r": X[c] + w[c] - pad / 2 - tw, "c": X[c] + (w[c] - pad - tw) / 2}[al[c]])
    if r.random() < .92:
        for c in cols: cell(c, [(head[c], None)])
        d.nl(r.uniform(.8, 1.2))
    for q in rows:
        words, lines = q["name"].split(), [[]]
        for z in words:
            if lines[-1] and fo.getlength(" ".join(lines[-1] + [z])) > w["name"] - pad: lines.append([])
            lines[-1].append(z)
        for c in cols: cell(c, [(" ".join(lines[0]) if c == "name" else q[c], FIELD.get(c))])
        for l in lines[1:]: d.y += d.base * 1.35; cell("name", [(" ".join(l), "ITEM_NAME")])
        if r.random() < .06: d.y += d.base * 1.35; d.put(r.choice(["SN: " + digits(r, 8), "Garansi 1 tahun", "warranty 12 months"]), X["name"], d.base - 2)
        d.nl(r.uniform(.8, 1))
    # totals
    d.nl(.4); D = tot * r.choice([5, 10]) // 100 if r.random() < .2 and "vat" not in cols else 0; V = (tot - D) * r.choice([10, 11, 12]) // 100 if r.random() < .5 and "vat" not in cols else 0; G = tot - D + V
    block = []
    if D or V or r.random() < .4: block.append((r.choice(["Subtotal", "Sub Total", "SUBTOTAL", "Jumlah", "DPP"]) if not en else r.choice(["Subtotal", "Sub Total", "Net Total"]), tot, "SUBTOTAL"))
    if D: block.append((L("Discount", r.choice(["Diskon", "Potongan"])), D, "DISCOUNT"))
    if V: block.append((L(r.choice(["Tax", "VAT", "Sales Tax"]), r.choice(["PPN 11%", "PPN", "Pajak", "PPN 12%"])), V, "TAX"))
    block.append((L(r.choice(["Total", "Total Due", "Amount Due", "TOTAL"]), r.choice(["Total", "TOTAL", "Grand Total", "Total Tagihan", "Total Bayar", "Jumlah Total"])), G, "TOTAL"))
    if not en and r.random() < .15: dp = G // 2; block += [("DP", dp, None), (r.choice(["Sisa", "Sisa Tagihan"]), G - dp, None)]
    for k, v, f in block: d.put(k, xl); right([(S(v), f)], R - pad / 2); d.y += d.base * 1.9
    for x in r.sample(["Terima kasih atas kepercayaan Anda", "Pembayaran ke " + r.choice(BANKS) + " " + acct(r, False), "a.n. " + person(r), "Hormat kami,", "Barang yang sudah dibeli tidak dapat dikembalikan", "Payment due within 14 days", "Terbilang: lima ratus ribu rupiah"], r.randint(0, 4)): d.left(x, d.base - 1)


PROVIDERS = {"BCA": bca, "Mandiri": mandiri, "BRI": bri, "BNI": bni, "GoPay": gopay, "OVO": ovo, "DANA": dana, None: lambda d, r: (invoice if r.random() < .65 else receipt)(d, r)}
CONF = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "S": "5", "8": "B", "B": "8", ".": ",", "•": "*", "-": "_", "I": "l"}


def make(seed, only=None, noise=True):
    r = random.Random(seed)
    prov = r.choices(list(PROVIDERS), [1] * 7 + [5])[0] if only is None else r.choice(only)
    d = Doc(r); PROVIDERS[prov](d, r); d.provider = prov
    segs, tags = [], []
    skew = r.uniform(-.03, .03) if noise and r.random() < .4 else 0
    for pieces, b, size in d.lines:
        words = [(w, f) for t, f in pieces for w in t.split()]
        if noise:
            if all(f is None for _, f in words) and r.random() < .04: continue
            words = [("".join(CONF[c] if c in CONF and r.random() < .012 else c for c in w), f) for w, f in words]
            m = [words[0]] if words else []                     # lost spaces, as real OCR does
            for w, f in words[1:]:
                if r.random() < .06 and f == m[-1][1]: m[-1] = (m[-1][0] + w, f)
                else: m.append((w, f))
            words = m
        if not words: continue
        j = lambda: r.uniform(-2, 2) if noise else 0
        dy = skew * (b[0] + b[2]) / 2
        segs.append(Seg(" ".join(w for w, _ in words), (b[0] + j(), b[1] + j() + dy, b[2] + j(), b[3] + j() + dy)))
        tags.append([f for _, f in words])
    return dict(segs=segs, tags=tags, provider=prov, doc=d)


def truth(ex):
    """Expected field values: first mention, joined over wrapped rows. Items are grouped by row."""
    out = {}
    for pieces, b, _ in ex["doc"].lines:
        for t, f in pieces:
            if f: out.setdefault(f, []).append((t, b))
    return out


def render(ex, path=None):
    """Plain black-on-white image with a SAMPLE mark, for OCR tests only."""
    d = ex["doc"]; im = Image.new("RGB", (d.W, int(d.y + 60)), "white"); g = ImageDraw.Draw(im)
    for pieces, b, size in d.lines: g.text((b[0], b[1]), " ".join(t for t, _ in pieces), font=font(d.f, size), fill=(40, 40, 45))
    g.text((8, 6), "SAMPLE / CONTOH - data palsu", font=font(0, 13), fill=(190, 60, 60))
    if path: im.save(path, quality=85)
    return im
