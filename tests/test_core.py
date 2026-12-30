import cv2, numpy as np
from ocrtx import normalize as N, pipeline as P, rules, synth


def test_amounts():
    for s, v in {"IDR 50,000.00": 50000, "Rp50.000": 50000, "Rp 50.000,00": 50000, "Rp. 2.400.000": 2400000, "Rp0": 0, "IDR 12,000,000.00": 12000000, "Rp12.5OO": 12500}.items():
        assert N.amount(s) == v, s

def test_dates():
    assert N.date("3 Feb 2026 12:34:56") == "2026-02-03T12:34:56"
    assert N.date("3 Mei 2025, 09:05 WIB") == "2025-05-03T09:05"
    assert N.date("17 Agustus 2024") == "2024-08-17"

def test_mask(): assert N.account("123 - 4** - **56") == "1234****56"

def test_money_repair():
    assert P.merge({"AMOUNT": 50000, "FEE": 1000, "TOTAL": 50000}, {"TOTAL": 51000})["TOTAL"] == 51000

def test_provider_is_issuer_not_receiving_bank():
    for i in range(60):
        ex = synth.make(i, ["Mandiri"], noise=False); assert rules.provider(ex["segs"]) in ("Mandiri", None)

def test_api_end_to_end():
    from fastapi.testclient import TestClient
    from api import app
    ex = next(e for e in (synth.make(s, ["BCA"], False) for s in range(99)) if "FEE" in synth.truth(e)); im = np.asarray(synth.render(ex))[:, :, ::-1]
    c = TestClient(app); r = c.post("/extract", files={"file": ("a.png", cv2.imencode(".png", im)[1].tobytes())})
    assert r.status_code == 200 and r.json()["provider"] == "BCA" and r.json()["checks"]["amount_plus_fee_equals_total"]
    assert c.post("/extract", files={"file": ("a.txt", b"nope")}).status_code == 415

def test_bank_glued_to_account():
    assert P.unglue("BNI•****366") == "BNI • ****366" and P.unglue("BSI-406") == "BSI - 406"
    assert P.unglue("INV/2023/01") == "INV/2023/01"
    assert N.account("*2485213398") == "2485213398" and N.account("******366") == "****366"


def S(t, x, y, w=120): return P.Seg(t, (x, y, x + w, y + 20))

GOOD = {"AMOUNT": 1000, "RECEIVER": "A", "REFERENCE": "12345202601021205010", "DATE": "2026-01-02T12:05:01"}

def test_review_reasons():
    assert P.review(GOOD, "BCA", []) == []
    assert P.review(GOOD, "OVO", []) == ["provider_not_verified"] and P.review(GOOD, None, []) == ["provider_not_verified"]
    assert P.review({**GOOD, "DATE": "2026-01-01"}, "BCA", []) == ["reference_date_mismatch"]
    assert P.review({**GOOD, "FEE": 500, "TOTAL": 9000}, "BCA", []) == ["amounts_do_not_add_up"]
    assert set(P.review({}, "BCA", [])) == {"amount_missing", "reference_missing", "receiver_missing"}

def test_incomplete_name_is_flagged():
    cut = [S("Name", 20, 100, 60), S("Cxxxxx", 390, 128), S("Phone No.", 20, 200), S("0812", 390, 200)]
    assert P.incomplete(cut) == ["receiver"]
    assert P.incomplete(cut + [S("Axxx Bxxxx", 350, 100)]) == []
    assert P.incomplete([S("Nama", 20, 100, 60), S("BUDI", 20, 128)]) == []      # value printed under its label

def test_blank_image():
    r = P.extract(np.full((300, 300, 3), 255, np.uint8)); assert r["needs_review"] and r["amount"] is None

def test_simultaneous_requests_match_single_ones():
    from concurrent.futures import ThreadPoolExecutor
    ims = [np.asarray(synth.render(synth.make(s, [p], False)))[:, :, ::-1] for s, p in ((1, "BCA"), (2, "BRI"), (3, "DANA"))]
    strip = lambda r: {k: v for k, v in r.items() if k != "ms"}
    one = [strip(P.extract(i)) for i in ims]
    with ThreadPoolExecutor(3) as ex: assert [strip(r) for r in ex.map(P.extract, ims)] == one

def test_real_mandiri_mistakes():
    assert N.reference("Ref.2601021122000000123") == N.reference("No. Ref. 2601021122000000123") == "2601021122000000123"
    assert N.reference("1234520260102083746020TRF0000000123") == "1234520260102083746020TRF0000000123"
    assert N.bank("BankMandiri") == "Bank Mandiri" and N.bank("BANK BRI") == "BANK BRI" and N.bank("BCA") == "BCA"
    assert N.account("- 6789") == "****6789" and N.account("1234567890123") == "1234567890123"
    assert P.unglue("Bank Mandiri - ……6789") == "Bank Mandiri - ••••6789"


def test_model_parts(tmp_path, monkeypatch):
    from ocrtx import modelfile as M
    import pytest
    monkeypatch.setattr(M, "PART", 10); src = tmp_path / "model.onnx"; src.write_bytes(bytes(range(35)))
    M.split(str(tmp_path)); src.unlink(); assert len(list(tmp_path.glob("*.part*"))) == 4
    assert M.join(str(tmp_path)) and src.read_bytes() == bytes(range(35))
    src.unlink(); (tmp_path / "model.onnx.part1").write_bytes(b"x")
    with pytest.raises(RuntimeError): M.join(str(tmp_path))
    assert not src.exists()

def test_api_key(monkeypatch):
    from fastapi.testclient import TestClient
    import api
    im = {"file": ("a.png", cv2.imencode(".png", np.full((60, 60, 3), 255, np.uint8))[1].tobytes())}; c = TestClient(api.app)
    monkeypatch.setattr(api, "API_KEY", "secret")
    assert c.post("/extract", files=im).status_code == 401 and c.post("/extract", files=im, headers={"X-API-Key": "no"}).status_code == 401
    assert c.post("/extract", files=im, headers={"X-API-Key": "secret"}).status_code == 200 and c.get("/health").status_code == 200


def test_quantity():
    for s, v in {"2": 2, "2,00": 2, "2x": 2, "10 pcs": 10, "1,5": 1.5, "": None, "x": None}.items(): assert N.quantity(s) == v, s

def row(n, name=None, qty=None, unit=None, price=None):
    return [(f, t, .9, n) for f, t in (("ITEM_NAME", name), ("ITEM_QTY", qty), ("ITEM_UNIT_PRICE", unit), ("ITEM_PRICE", price)) if t]

def test_items_follow_table_rows():
    sp = row(1, "Kertas A4", "2", "50.000", "100.000") + row(2, "80 gsm") + row(3, "Tinta", "1,00", "75.000", "75.000")
    assert P.group_items(sp) == [{"name": "Kertas A4 80 gsm", "qty": 2, "unit_price": 50000, "price": 100000}, {"name": "Tinta", "qty": 1, "unit_price": 75000, "price": 75000}]

def test_address_above_table_is_not_an_item():
    sp = row(1, "Jalan Contoh") + row(2, "Tinta", "1", "75.000", "75.000")
    assert [i["name"] for i in P.group_items(sp)] == ["Tinta"]
    assert [i["name"] for i in P.group_items(row(1, "Kopi") + row(2, "Teh"))] == ["Kopi", "Teh"]      # a list without prices is kept

def test_wrong_items_are_flagged():
    it = [{"name": "A", "qty": 2, "unit_price": 50000, "price": 100000}, {"name": "B", "qty": 1, "unit_price": 75000, "price": 75000}]
    assert P.check_items(it, {"TOTAL": 175000}) is True
    assert P.check_items(it, {"SUBTOTAL": 175000, "TAX": 19250, "TOTAL": 194250}) is True
    assert P.check_items(it[:1], {"TOTAL": 175000}) is False                                    # a line was missed
    assert P.check_items([{**it[0], "price": 2}, it[1]], {"TOTAL": 175000}) is False
    assert P.check_items([], {"TOTAL": 175000}) is None
    assert "items_do_not_add_up" in P.review(dict(GOOD, TOTAL=1000), "BCA", [], it)
