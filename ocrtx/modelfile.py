"""GitHub blocks files over 100 MB, so model.onnx is stored in parts.
python -m ocrtx.modelfile join    build models/model.onnx from the parts and check it
python -m ocrtx.modelfile split   replace the parts after training a new model"""
import glob, hashlib, os, sys

PART = 45_000_000


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()


def join(d):
    """Returns True if model.onnx is ready."""
    out, parts = os.path.join(d, "model.onnx"), sorted(glob.glob(os.path.join(d, "model.onnx.part*")))
    if os.path.exists(out): return True
    if not parts: return False
    tmp = out + ".tmp"
    with open(tmp, "wb") as f:
        for p in parts:
            with open(p, "rb") as g: f.write(g.read())
    if _sha(tmp) != open(os.path.join(d, "model.onnx.sha256")).read().split()[0]:
        os.remove(tmp); raise RuntimeError("Model parts are incomplete or damaged. Download the repository again.")
    os.replace(tmp, out)
    return True


def split(d):
    src = os.path.join(d, "model.onnx")
    for p in glob.glob(src + ".part*"): os.remove(p)
    with open(src, "rb") as f:
        i = 0
        while b := f.read(PART):
            with open(f"{src}.part{i}", "wb") as g: g.write(b)
            i += 1
    with open(src + ".sha256", "w") as f: f.write(f"{_sha(src)}  model.onnx\n")


if __name__ == "__main__":
    d = sys.argv[2] if len(sys.argv) > 2 else "models"
    {"join": join, "split": split}[sys.argv[1]](d)
