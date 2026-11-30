#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 scripts/check-public.py
go test ./...
(cd web && npm ci && npm run build)
mkdir -p dist/bin
tr -d '\r' < scripts/fc-passctl.sh > dist/bin/fc-passctl
chmod 755 dist/bin/fc-passctl
CGO_ENABLED=0 go build -trimpath -o dist/bin/fc-pass ./cmd/fc-pass
CGO_ENABLED=0 go build -trimpath -o dist/bin/fc-pass-agent ./cmd/fc-pass-agent
