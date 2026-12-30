"""End-to-end check on real receipt photos: CORD test images -> OCR -> extraction."""
import sys, time
import cv2, numpy as np, json
from datasets import load_dataset
from ocrtx import pipeline as P, normalize as N

ds = load_dataset("naver-clova-ix/cord-v2", split="test"); res = {u: [0, 0, 0, 0] for u in ("rules", "both")}; ms = []
for r in ds:
    gt = json.loads(r["ground_truth"])["gt_parse"]; tot = gt.get("total") or {}; tot = tot[0] if isinstance(tot, list) else tot
    want = tot.get("total_price"); want = N.amount(want[0] if isinstance(want, list) else want)
    menu = gt.get("menu") or []; menu = [menu] if isinstance(menu, dict) else menu
    names = {N.key(m["nm"]) for m in menu if isinstance(m, dict) and isinstance(m.get("nm"), str)}
    img = cv2.cvtColor(np.asarray(r["image"].convert("RGB")), cv2.COLOR_RGB2BGR); k = 2000 / max(img.shape[:2])
    if k < 1: img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    t = time.time(); segs = P.read_segments(img); ms.append(time.time() - t)
    for u in res:
        v, items = P.extract_segments(segs, u); c = res[u]
        if want: c[0] += v.get("TOTAL", v.get("AMOUNT")) == want; c[1] += 1
        c[2] += len(names & {N.key(i["name"]) for i in items}); c[3] += len(names)
for u, c in res.items(): print(f"CORD photos, {u}: total right {c[0]}/{c[1]}, item names exactly right {c[2]}/{c[3]}")
print(f"OCR seconds per photo, median {np.median(ms):.2f}")
