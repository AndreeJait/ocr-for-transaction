# Transaction OCR

An API that reads a photo or screenshot of an Indonesian transfer slip or receipt and returns JSON: amount, fee, total, date, reference, receiver, sender, merchant, provider and items. It runs on CPU, in about 1 second per slip on an Apple Silicon Mac.

```json
{
  "provider": "BCA", "currency": "IDR",
  "amount": 50000, "fee": 1000, "total": 51000,
  "date": "2026-02-03T12:34:56", "reference": "1234520260203123456...",
  "receiver": {"name": "BUDI SANTOSO", "account": "1234567890", "bank": null},
  "sender": {"name": null, "account": "1234****56", "bank": null},
  "merchant": null, "items": [],
  "checks": {"amount_plus_fee_equals_total": true},
  "needs_review": false, "review_reasons": []
}
```

(Example values are made up.) A field that isn't printed on the document is `null`. Some slips print only a total, so use `total`, and fall back to `amount` when it is empty.

## Status: v1.0.0

| Provider | Tested on real slips |
|---|---|
| BCA | 5 slips, all fields correct |
| Mandiri | 1 slip, all fields correct |
| BRI, BNI, GoPay, OVO, DANA | Not yet. Trained on generated data only |
| Shop receipts | Total correct on 85 of 95 CORD test photos, with an earlier version of the OCR step |

This is a small test. **Do not use the result as proof of payment.** The API reads what is printed and cannot tell whether a slip is genuine. Check the money against your bank statement.

## Run with Docker

    git clone https://github.com/AndreeJait/ocr-for-transaction.git
    cd ocr-for-transaction
    docker compose up --build -d

Open http://localhost:8000/docs, or:

    curl -F "file=@slip.jpg" http://localhost:8000/extract

On a Mac you can double-click `Start API.command` and `Stop API.command` instead. The first build needs internet. After that the API works offline, and it does not save uploaded images.

## Settings

Copy `.env.example` to `.env` and edit it.

| Variable | Default | Meaning |
|---|---|---|
| `OCRTX_BIND` | `127.0.0.1` | Who can connect. `0.0.0.0` allows other machines, and then a key is required |
| `OCRTX_PORT` | `8000` | Port on the host |
| `OCRTX_API_KEY` | empty | Clients must send it in the `X-API-Key` header. Create one with `openssl rand -hex 32` |
| `OCRTX_VERIFIED` | `BCA` | Providers you trust, for example `BCA,Mandiri`. All others are flagged for review |
| `OCRTX_THREADS` | `2` | CPU threads per model. More was slower in tests |

    curl -H "X-API-Key: YOUR-KEY" -F "file=@slip.jpg" http://YOUR-SERVER:8000/extract

The API speaks plain HTTP. On the internet, put it behind a reverse proxy with HTTPS. It uses about 600 MB of memory, so 2 GB is comfortable.

## Deploy with Komodo

This deploys as an **internal tool**: the Stack runs on its own `ocr-net` Docker
network, is **not** attached to the public `homeserver` network, and publishes **no
host ports**. It also joins the external `private_net` network, so Nginx Proxy Manager
can serve it to Tailscale devices at `https://ocr.home.andree-panjaitan.my.id`. Only
containers on `ocr-net` or `private_net` can reach it. `private_net` must exist before
you deploy (the `private-gateway` stack creates it). The compose file is
[`deploy/komodo-compose.yaml`](deploy/komodo-compose.yaml); the Stack config is in
[`komodo.toml`](komodo.toml).

1. In [Komodo](https://komo.do), create a **secret variable** named `OCRTX_API_KEY`
   (value from `openssl rand -hex 32`). The API refuses to start without it, because
   it listens on `0.0.0.0` for other containers on `ocr-net`.
2. Create a **Stack** with a Git repo source using the values in `komodo.toml`
   (run directory `deploy`, file `komodo-compose.yaml`), or paste that file into a
   Resource Sync. Keep **`run_build` on** — the image is built on your server from
   this repo; without it a redeploy keeps the old image.
3. Deploy. Check health from inside the network (no host port is exposed):

       docker run --rm --network ocr-net curlimages/curl -fsS http://transaction-ocr:8000/health

   It should answer `"model_loaded": true`.

**Letting an app call it.** Add the consumer's service to the external `ocr-net`
network and call `http://transaction-ocr:8000/extract` with an `X-API-Key` header:

```yaml
services:
  your-app:
    networks: [default, ocr-net]
networks:
  ocr-net:
    external: true
```

- To deploy on every push, enable the Stack's webhook in Komodo and add its URL to
  the GitHub repository.
- Want it reachable on the host for testing? Add `ports: ["127.0.0.1:8000:8000"]` to
  the `api` service — but that re-exposes it on the host, so only do it deliberately.

## Use as a skill

This repo ships a Claude Code / Claude skill at
[`.claude/skills/transaction-ocr/`](.claude/skills/transaction-ocr/). It lets an
assistant read a slip image and return the structured JSON by calling the deployed
service. When you work inside this repo it is picked up automatically; to use it
anywhere, copy the folder into your skills directory:

    cp -r .claude/skills/transaction-ocr ~/.claude/skills/

The skill's script reaches the isolated service over `ocr-net` by default (no port
needed). It reads the API key from `OCRTX_API_KEY`, or from `~/.config/ocrtx/key`.
Set `OCRTX_URL` (e.g. `http://127.0.0.1:8000`) to call it over plain HTTP instead.

    .claude/skills/transaction-ocr/scripts/ocr-extract.sh slip.jpg

## Review reasons

`needs_review` is `true` when any of these apply. `false` means no problem was found. It is not a guarantee.

| Reason | Meaning |
|---|---|
| `provider_not_verified` | Provider unknown, or not in `OCRTX_VERIFIED` |
| `amount_missing`, `reference_missing`, `receiver_missing` | Not found on the image |
| `amounts_do_not_add_up` | Amount + fee is not the total |
| `receiver_incomplete` (or another field) | The first line of the value was not read |
| `reference_date_mismatch` | The date inside a BCA reference differs from the slip's date |

## How it works

1. RapidOCR (PP-OCRv6 small) reads the text and its position. Unclear lines are read twice.
2. A LiLT model labels each word. Label rules fill in a missing reference, date or amount.
3. Values are cleaned and checked.

| Path | Purpose |
|---|---|
| `api.py`, `ocrtx/` | The API and extraction code |
| `ocrtx/synth.py` | Generates fake training documents. Images are plain and marked SAMPLE |
| `models/` | The trained model, in parts because GitHub blocks files over 100 MB. They are joined and checked automatically |
| `train.py`, `train_transaction_ocr.ipynb` | Training. The notebook runs on a Colab T4 |
| `evaluate.py`, `cord_test.py` | Scores on fake documents and on real CORD receipts |
| `tests/` | `pip install -r requirements.txt pytest httpx && python -m pytest tests` |

After training a new model, copy its files into `models/` and run `python -m ocrtx.modelfile split`.

## Privacy

Never commit real slips. `.gitignore` is an allow-list: new files and folders in the project root are ignored unless listed there, and images are always ignored.

## Credits

- [LiLT](https://huggingface.co/SCUT-DLVCLab/lilt-roberta-en-base): base model, MIT
- [CORD](https://github.com/clovaai/cord) by Park et al. (2019), "CORD: A Consolidated Receipt Dataset for Post-OCR Parsing": used for training, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), labels converted to this project's fields
- [RapidOCR](https://github.com/RapidAI/RapidOCR) and [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR): text recognition

## License

[MIT](LICENSE)

This project is not affiliated with any bank or wallet named here.
