#!/bin/bash
# Double-click to build and start the Transaction OCR API in Docker.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.orbstack/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
stop() { echo; echo "PROBLEM: $1"; read -r -p "Press Enter to close."; exit 1; }

command -v docker >/dev/null || stop "Docker was not found. Open OrbStack, then try again."
docker info >/dev/null 2>&1 || stop "Docker is not running. Open OrbStack, then try again."
if [ -z "$(docker compose ps -q api 2>/dev/null)" ] && lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
  stop "Another program is using port 8000. If you started the API with uvicorn, press Ctrl+C in that window first."
fi

echo "Building and starting. The first time takes a few minutes..."
docker compose up --build -d || stop "The build failed. Check the last lines above for the error."

for _ in $(seq 60); do
  if curl -fs http://127.0.0.1:8000/health; then
    echo; echo "The API is running: http://localhost:8000/docs"
    open http://localhost:8000/docs
    exit 0
  fi
  sleep 2
done
docker compose logs --tail 40
stop "The container started but the API did not answer. Check the lines above for the error."
