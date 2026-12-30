"""Score extraction on fake documents (positions only, no OCR): python evaluate.py [rules|model|both] [n]"""
import sys, collections
from ocrtx import pipeline as P, rules, synth, normalize as N
from ocrtx.encode import words_of

SCALARS = ["AMOUNT", "FEE", "TOTAL", "RECEIVER", "RECEIVER_ACCOUNT", "RECEIVER_BANK", "SENDER", "SENDER_ACCOUNT", "SENDER_BANK", "REFERENCE", "MERCHANT", "DATE", "SUBTOTAL", "TAX", "DISCOUNT"]


def gold(ex):
    """Right answers from the generator's own labels. A value printed twice may match either print."""
    sp = P.spans([(w, t or "O", 1.0, row) for w, _, t, row, _ in words_of(ex["segs"], ex["tags"])])
    g = {}
    for f, t, _, _ in sp:
        if f in SCALARS and f != "DATE" and (v := P.clean(f, t)) is not None: g.setdefault(f, []).append(v)
    best, items = P.from_spans(sp)
    if "DATE" in best: g["DATE"] = [best["DATE"]]
    return g, items


def score(use="rules", n=700, seed0=10_000_000, noise=True, only=None):
    hit, tot, extra = collections.Counter(), collections.Counter(), collections.Counter(); prov = [0, 0]; perp = collections.defaultdict(lambda: [0, 0]); items = [0, 0]
    for i in range(n):
        ex = synth.make(seed0 + i, only, noise); g, gi = gold(ex); v, it = P.extract_segments(ex["segs"], use)
        for f in SCALARS:
            if f in g:
                tot[f] += 1; ok = any(N.key(v.get(f)) == N.key(x) for x in g[f])
                hit[f] += ok; perp[ex["provider"]][0] += ok; perp[ex["provider"]][1] += 1
            elif v.get(f) is not None: extra[f] += 1
        if ex["provider"]: prov[0] += rules.provider(ex["segs"]) == ex["provider"]; prov[1] += 1
        if gi: items[0] += [(N.key(i.get('name')), i.get('qty'), i.get('unit_price'), i.get('price')) for i in it] == [(N.key(i.get('name')), i.get('qty'), i.get('unit_price'), i.get('price')) for i in gi]; items[1] += 1
    print(f"== {use}, {n} documents")
    for f in SCALARS:
        if tot[f]: print(f"{f:17}{100*hit[f]/tot[f]:6.1f}%  of {tot[f]:<5} wrongly filled when absent: {extra[f]}")
    print("provider", f"{100*prov[0]/max(prov[1],1):.1f}%", "| all items right", f"{100*items[0]/max(items[1],1):.1f}%")
    print("by layout", {str(k): f"{100*a/b:.1f}%" for k, (a, b) in perp.items()})
    return sum(hit.values()) / sum(tot.values())


if __name__ == "__main__":
    print(f"overall {100*score(sys.argv[1] if len(sys.argv) > 1 else 'rules', int(sys.argv[2]) if len(sys.argv) > 2 else 700):.1f}%")
