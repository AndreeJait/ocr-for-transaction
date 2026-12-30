#!/bin/bash
# Double-click to stop the Transaction OCR API.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.orbstack/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
docker compose down
