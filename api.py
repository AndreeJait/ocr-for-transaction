"""Transaction OCR API. Open http://localhost:8000/docs to try it."""
import hmac, os
from contextlib import asynccontextmanager
import cv2, numpy as np
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.security import APIKeyHeader
from ocrtx import pipeline

VERSION = "1.1.0"
MAX_BYTES, MAX_SIDE = 10 * 1024 * 1024, 2000
API_KEY = os.environ.get("OCRTX_API_KEY", "").strip()
if not API_KEY and os.environ.get("OCRTX_BIND", "127.0.0.1") not in ("127.0.0.1", "localhost", "::1"):
    raise SystemExit("Set OCRTX_API_KEY before opening the API to other computers (OCRTX_BIND is not 127.0.0.1).")


@asynccontextmanager
async def warm_up(_):
    pipeline.extract(np.full((400, 300, 3), 255, np.uint8)); pipeline.tagger()   # load the models before the first request
    yield


app = FastAPI(title="Transaction OCR", version=VERSION, lifespan=warm_up)


def check_key(key: str | None = Depends(APIKeyHeader(name="X-API-Key", auto_error=False))):
    if API_KEY and not hmac.compare_digest((key or "").encode(), API_KEY.encode()):
        raise HTTPException(401, "Missing or wrong X-API-Key")


@app.get("/health")
def health():
    return {"ok": True, "version": VERSION, "model_loaded": bool(pipeline.tagger())}


@app.post("/extract", dependencies=[Depends(check_key)])
async def extract(file: UploadFile = File(...)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES: raise HTTPException(413, "Image is larger than 10 MB")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if img is None: raise HTTPException(415, "Send a JPG, PNG or WebP image")
    k = MAX_SIDE / max(img.shape[:2])
    if k < 1: img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return await run_in_threadpool(pipeline.extract, img)
