#!/usr/bin/env bash
# Extract transaction data from a slip/receipt image using the Transaction OCR service.
#
# Usage:   ocr-extract.sh <image-path>
# Output:  the service's JSON on stdout.
#
# Env:
#   OCRTX_API_KEY  API key (falls back to ~/.config/ocrtx/key).
#   OCRTX_URL      Base URL (e.g. http://127.0.0.1:8000). If unset, reach the
#                  isolated service over the ocr-net Docker network instead.
#   OCRTX_NET      Docker network to join when OCRTX_URL is unset (default: ocr-net).
set -euo pipefail

img="${1:-}"
if [ -z "$img" ]; then echo "usage: ocr-extract.sh <image-path>" >&2; exit 2; fi
if [ ! -f "$img" ]; then echo "no such file: $img" >&2; exit 2; fi

key="${OCRTX_API_KEY:-}"
if [ -z "$key" ] && [ -r "$HOME/.config/ocrtx/key" ]; then
  key="$(tr -d '[:space:]' < "$HOME/.config/ocrtx/key")"
fi

url="${OCRTX_URL:-}"

if [ -n "$url" ]; then
  # Service reachable over plain HTTP (published port or remote install).
  exec curl -fsS \
    ${key:+-H "X-API-Key: $key"} \
    --form-string "" -F "file=@${img}" \
    "${url%/}/extract"
fi

# No URL: the deploy publishes no ports and lives only on the ocr-net Docker
# network. Reach it by running a one-shot curl container attached to that network.
command -v docker >/dev/null 2>&1 || {
  echo "docker not found, and OCRTX_URL is not set — cannot reach the isolated service." >&2
  exit 3
}
net="${OCRTX_NET:-ocr-net}"
dir="$(cd "$(dirname "$img")" && pwd)"
base="$(basename "$img")"

exec docker run --rm --network "$net" \
  --user "$(id -u):$(id -g)" \
  -v "$dir":/in:ro -w /in \
  curlimages/curl:latest \
  -fsS ${key:+-H "X-API-Key: $key"} \
  -F "file=@${base}" \
  http://transaction-ocr:8000/extract
