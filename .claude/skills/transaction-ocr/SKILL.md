---
name: transaction-ocr
description: Read an Indonesian bank-transfer slip or receipt image and return structured JSON (amount, fee, total, date, reference, sender, receiver, merchant, items). Use whenever the user shares a photo or screenshot of a transfer slip, payment proof, struk, or receipt and wants the fields extracted or the amount/reference read off it. Calls a self-hosted Transaction OCR service.
---

# Transaction OCR

Extract structured data from a photo or screenshot of an Indonesian transfer slip
or receipt by sending it to the self-hosted **Transaction OCR** API. The service
returns JSON with `amount`, `fee`, `total`, `date`, `reference`, `sender`,
`receiver`, `merchant`, `items`, plus `needs_review` / `review_reasons` sanity flags.

## When to use

Use this skill when the user provides (or points at) an image of a transfer slip,
payment proof, *struk*, or receipt and wants the fields read off it — for example
"how much was this transfer", "pull the reference number", or "turn these receipts
into a table". One image per call.

## How to run

Run the helper script with the path to the image:

```bash
.claude/skills/transaction-ocr/scripts/ocr-extract.sh /path/to/slip.jpg
```

It prints the API's JSON to stdout. Parse it and answer the user's question;
show the JSON itself only if they ask for it.

### Configuration (environment)

The script needs to know where the OCR service is and the API key:

- `OCRTX_API_KEY` — the key the service requires. If unset, the script falls back
  to `~/.config/ocrtx/key` (where the deploy writes it on the host).
- `OCRTX_URL` — base URL of the service, e.g. `http://127.0.0.1:8000`. **Leave this
  unset for the default homeserver deploy**, which has no published port: the script
  then reaches the container over the internal `ocr-net` Docker network by running a
  one-shot `curl` container on it. Set `OCRTX_URL` only when the service is reachable
  over plain HTTP (a published port, or a remote install).
- `OCRTX_NET` — Docker network name to attach to when no `OCRTX_URL` is set
  (default `ocr-net`).

## Reading the result

- A field not printed on the document is `null`. Some slips print only a total, so
  prefer `total` and fall back to `amount` when `total` is empty.
- `needs_review: true` means a check failed — surface `review_reasons` to the user
  rather than presenting the numbers as confirmed.
- This reads what is printed; it is **not** proof of payment. Do not tell the user a
  payment is verified — suggest they check against the bank statement.

## Errors

- `401` — missing/wrong API key; check `OCRTX_API_KEY`.
- `413` — image larger than 10 MB; downscale and retry.
- `415` — not a JPG/PNG/WebP image.
- Connection refused / network not found — the service isn't deployed or `ocr-net`
  doesn't exist yet; see the repo's "Deploy with Komodo" section.
