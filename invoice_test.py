"""End-to-end check on public synthetic invoices that are never used for training.
A: Voxel51/high-quality-invoice-images-for-ocr (ODbL), first 100 annotated images
B: drew-ipp/invoice-extraction-benchmark (CC BY 4.0), images and one-page PDFs with line items"""
import json, os, re, sys, collections
import cv2, numpy as np
from huggingface_hub import hf_hub_download, list_repo_files
from ocrtx import pipeline as P, normalize as N


def num(s):
    s = re.sub(r"[^\d.,]", "", str(s if s is not None else "")); m = re.search(r"[.,](\d{1,2})$", s)
    return None if not re.search(r"\d", s) else float((re.sub(r"\D", "", s[:m.start()]) or "0") + "." + m[1]) if m else float(re.sub(r"\D", "", s))


def score(name, docs):
    c = collections.Counter(); shown = 0
    for img, items, total in docs:
        k = 2000 / max(img.shape[:2])
        if k < 1: img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        r = P.extract(img); got = list(r["items"]); c["docs"] += 1; c["items"] += len(items); c["returned"] += len(got); full = len(got) == len(items)
        eq = lambda a, b: a is not None and b is not None and abs(a - b) < .011
        for d, q, p in items:
            h = next((g for g in got if N.key(g["name"]) == N.key(d)), None); c["name"] += h is not None
            h = h or next((g for g in got if N.key(d)[:12] == N.key(g["name"])[:12]), None)
            if h: got.remove(h); c["qty"] += eq(h.get("qty"), q); c["qty_n"] += q is not None; c["price"] += eq(h.get("price"), p); full &= (q is None or eq(h.get("qty"), q)) and eq(h.get("price"), p)
            else: full = False
        c["all"] += full; c["total"] += eq(r["total"] if r["total"] is not None else r["amount"], total); c["total_n"] += total is not None
        bad = "items_do_not_add_up" in r["review_reasons"]; c["wrong"] += not full; c["wrong_flagged"] += bad and not full; c["right_flagged"] += bad and full
        if not full and shown < 3: shown += 1; print("  example:", items[:3], "->", r["items"][:3])
    n = max(c["items"], 1)
    print(f"{name}: {c['docs']} invoices, {c['items']} items | exact name {100*c['name']/n:.1f}% qty {100*c['qty']/n if c['qty_n'] else float('nan'):.1f}% line price {100*c['price']/n:.1f}% | whole invoice right {c['all']}/{c['docs']} | total {c['total']}/{c['total_n']} | wrong ones flagged {c['wrong_flagged']}/{c['wrong']}, right ones flagged {c['right_flagged']}", flush=True)


def set_a(n=100):
    repo = "Voxel51/high-quality-invoice-images-for-ocr"; s = json.load(open(hf_hub_download(repo, "samples.json", repo_type="dataset")))["samples"]
    for x in [x for x in s if x.get("json_annotation")][:n]:
        a = json.loads(x["json_annotation"]); path = x["filepath"]; path = path[path.index("data/"):] if "data/" in path else path
        items = [(" ".join(i["description"].split()), num(i["quantity"]), num(i["total_price"])) for i in a["items"]]
        yield cv2.imread(hf_hub_download(repo, path, repo_type="dataset")), items, num((a.get("subtotal") or {}).get("total"))


def set_b():
    from datasets import load_dataset
    import pypdfium2
    repo = "drew-ipp/invoice-extraction-benchmark"; files = list_repo_files(repo, repo_type="dataset")
    for x in load_dataset(repo, split="test"):
        e = x["expected"]; e = json.loads(e) if isinstance(e, str) else e; lines = e.get("lines") or []
        if not lines or (x.get("pages") or 1) != 1: continue
        f = next(f for f in files if f.endswith(x["file_name"])); p = hf_hub_download(repo, f, repo_type="dataset")
        img = np.asarray(pypdfium2.PdfDocument(p)[0].render(scale=2.2).to_pil().convert("RGB"))[:, :, ::-1].copy() if p.endswith(".pdf") else cv2.imread(p)
        val = lambda l, *ks: next((num(l[k]) for k in ks if l.get(k) is not None), None)
        yield img, [(" ".join(str(l.get("description")).split()), None, val(l, "amount")) for l in lines], num(e.get("total"))


if __name__ == "__main__":
    from itertools import islice
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    for name, f in (("A", set_a), ("B", set_b)):
        try: score(name, islice(f(), limit))
        except Exception as e: import traceback; traceback.print_exc()
