"""Fine-tune LiLT to label words, then export an int8 ONNX model for CPU.
python train.py --out models --docs 16000 --epochs 3 [--holdout OVO] [--cord]"""
import argparse, json, os, random, time
import numpy as np, torch
from tokenizers import Tokenizer
from ocrtx import synth
from ocrtx.encode import chunks, words_of
from ocrtx.schema import LABEL2ID, LABELS, Seg

MAX_TOKENS = 4000
CORD_MAP = {"menu.nm": "ITEM_NAME", "menu.cnt": "ITEM_QTY", "menu.price": "ITEM_PRICE", "menu.unitprice": "ITEM_UNIT_PRICE",
            "total.total_price": "TOTAL", "sub_total.subtotal_price": "SUBTOTAL", "sub_total.tax_price": "TAX", "sub_total.discount_price": "DISCOUNT"}


def cord(split):
    from datasets import load_dataset
    out = []
    for r in load_dataset("naver-clova-ix/cord-v2", split=split).remove_columns("image"):
        segs, tags = [], []
        for line in json.loads(r["ground_truth"])["valid_line"]:
            f = CORD_MAP.get(line["category"])
            for w in line["words"]:
                q = w["quad"]; t = w["text"].split()
                if t:
                    segs.append(Seg(" ".join(t), (min(q["x1"], q["x4"]), min(q["y1"], q["y2"]), max(q["x2"], q["x3"]), max(q["y3"], q["y4"]))))
                    tags.append([None if w.get("is_key") else f] * len(t))
        if segs: out.append(dict(segs=segs, tags=tags, provider=None))
    return out


def feats(tok, ex):
    ws = words_of(ex["segs"], ex["tags"])
    return [(i, b, [LABEL2ID[ws[k][2] or "O"] for k in wi]) for i, b, wi in chunks(tok, ws)]


def batches(data, bs, bos, eos, pad, shuffle):
    data = list(data)
    if shuffle: random.shuffle(data)
    pools = [sorted(data[i:i + bs * 50], key=lambda x: len(x[0])) for i in range(0, len(data), bs * 50)]
    bt = []
    for p in pools:                    # sorted by length: long invoices go in smaller batches to fit a 16 GB GPU
        cur = []
        for x in p:
            if cur and (len(cur) == bs or (len(cur) + 1) * (len(x[0]) + 2) > MAX_TOKENS): bt.append(cur); cur = []
            cur.append(x)
        if cur: bt.append(cur)
    if shuffle: random.shuffle(bt)
    for b in bt:
        n = max(len(x[0]) for x in b) + 2
        ids = torch.full((len(b), n), pad); bx = torch.zeros(len(b), n, 4, dtype=torch.long); y = torch.full((len(b), n), -100); m = torch.zeros(len(b), n, dtype=torch.long)
        for j, (i, bb, l) in enumerate(b):
            k = len(i); ids[j, :k + 2] = torch.tensor([bos] + i + [eos]); bx[j, 1:k + 1] = torch.tensor(bb); y[j, 1:k + 1] = torch.tensor(l); m[j, :k + 2] = 1
        yield ids, bx, m, y


@torch.no_grad()
def f1(model, data, sp, dev):
    model.eval(); tp = np.zeros(len(LABELS)); fp = tp.copy(); fn = tp.copy()
    for ids, bx, m, y in batches(data, 32, *sp, False):
        p = model(input_ids=ids.to(dev), bbox=bx.to(dev), attention_mask=m.to(dev)).logits.argmax(-1).cpu(); k = y >= 0
        for c in range(1, len(LABELS)):
            tp[c] += ((p == c) & (y == c) & k).sum(); fp[c] += ((p == c) & (y != c) & k).sum(); fn[c] += ((p != c) & (y == c) & k).sum()
    model.train()
    per = {LABELS[c]: round(float(2 * tp[c] / (2 * tp[c] + fp[c] + fn[c])), 4) for c in range(1, len(LABELS)) if tp[c] + fn[c]}
    return round(float(2 * tp[1:].sum() / max(2 * tp[1:].sum() + fp[1:].sum() + fn[1:].sum(), 1)), 4), per


def main(a):
    random.seed(0); torch.manual_seed(0); os.makedirs(a.out, exist_ok=True); dev = "cuda" if torch.cuda.is_available() else "cpu"
    if a.tiny:
        from transformers import LiltConfig, LiltForTokenClassification
        tok = Tokenizer.from_file(a.tiny)
        model = LiltForTokenClassification(LiltConfig(vocab_size=tok.get_vocab_size(), hidden_size=192, num_hidden_layers=3, num_attention_heads=6, intermediate_size=512, max_position_embeddings=514, pad_token_id=1, num_labels=len(LABELS)))
    else:
        from transformers import AutoTokenizer, LiltForTokenClassification
        AutoTokenizer.from_pretrained(a.base).save_pretrained(a.out); tok = Tokenizer.from_file(f"{a.out}/tokenizer.json")
        model = LiltForTokenClassification.from_pretrained(a.base, num_labels=len(LABELS))
    tok.no_padding(); tok.no_truncation(); tok.save(f"{a.out}/tokenizer.json")
    bos, eos, pad = tok.token_to_id("<s>"), tok.token_to_id("</s>"), tok.token_to_id("<pad>"); sp = (bos, eos, pad)
    json.dump(dict(bos=bos, eos=eos, labels=LABELS), open(f"{a.out}/ocrtx.json", "w"))
    use = [p for p in synth.PROVIDERS if not a.holdout or p != a.holdout]
    F = lambda exs: [f for e in exs for f in feats(tok, e)]
    train = F(synth.make(i, use) for i in range(a.docs))
    val = {"fake": F(synth.make(5_000_000 + i, use) for i in range(400))}
    if a.holdout: val["unseen " + a.holdout] = F(synth.make(6_000_000 + i, [a.holdout]) for i in range(200))
    if a.cord:
        train += F(cord("train")) * 4; val["CORD real receipts"] = F(cord("validation"))
    print(len(train), "training chunks on", dev, flush=True)
    model.to(dev).train(); steps = a.epochs * sum(1 for _ in batches(train, a.bs, *sp, False))
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=.01)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / (steps * .06 + 1), max(0, (steps - s) / steps)))
    amp = dev == "cuda"; scaler = torch.amp.GradScaler("cuda", enabled=amp); n = 0; t0 = time.time(); run = 0
    for ep in range(a.epochs):
        for ids, bx, m, y in batches(train, a.bs, *sp, True):
            with torch.autocast(dev, enabled=amp, dtype=torch.float16 if amp else torch.bfloat16):
                loss = model(input_ids=ids.to(dev), bbox=bx.to(dev), attention_mask=m.to(dev), labels=y.to(dev)).loss
            scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt); scaler.update(); opt.zero_grad(); sch.step(); n += 1; run += loss.item()
            if n % 100 == 0: print(f"step {n}/{steps} loss {run/100:.4f} {time.time()-t0:.0f}s", flush=True); run = 0
        for k, v in val.items(): print("epoch", ep + 1, k, *f1(model, v, sp, dev), flush=True)
    if a.cord: print("TEST CORD real receipts", *f1(model, F(cord("test")), sp, dev))
    if not a.no_export: export(model, a.out)


class Wrap(torch.nn.Module):
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, input_ids, bbox, attention_mask): return s.m(input_ids=input_ids, bbox=bbox, attention_mask=attention_mask).logits


def export(model, out):
    from onnxruntime.quantization import QuantType, quantize_dynamic
    import onnxruntime as ort
    w = Wrap(model.float().cpu()).eval(); x = (torch.randint(5, 100, (1, 24)), torch.randint(0, 1000, (1, 24, 4)).sort(-1).values, torch.ones(1, 24, dtype=torch.long)); names = ["input_ids", "bbox", "attention_mask"]
    torch.onnx.export(w, x, f"{out}/fp32.onnx", input_names=names, output_names=["logits"], opset_version=17, dynamo=False,
                      dynamic_axes={k: {0: "b", 1: "n"} for k in names + ["logits"]})
    w.eval()   # the exporter can switch it back to training mode
    quantize_dynamic(f"{out}/fp32.onnx", f"{out}/model.onnx", weight_type=QuantType.QInt8, per_channel=True)
    for n in (24, 300):   # export must also work for lengths it wasn't traced with
        y = (torch.randint(5, 100, (1, n)), torch.randint(0, 1000, (1, n, 4)).sort(-1).values, torch.ones(1, n, dtype=torch.long)); ref = w(*y).detach().numpy()
        for f in ("fp32", "model"):
            z = ort.InferenceSession(f"{out}/{f}.onnx", providers=["CPUExecutionProvider"]).run(None, dict(zip(names, [t.numpy() for t in y])))[0]
            print(f, "len", n, "max diff", round(float(np.abs(z - ref).max()), 4), "MB", round(os.path.getsize(f"{out}/{f}.onnx") / 1e6, 1))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); A = p.add_argument
    A("--out", default="models"); A("--base", default="SCUT-DLVCLab/lilt-roberta-en-base"); A("--docs", type=int, default=16000); A("--epochs", type=int, default=3); A("--bs", type=int, default=16)
    A("--lr", type=float, default=4e-5); A("--holdout"); A("--cord", action="store_true"); A("--tiny"); A("--no-export", action="store_true")
    main(p.parse_args())
