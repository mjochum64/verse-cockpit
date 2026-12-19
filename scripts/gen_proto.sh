#!/usr/bin/env bash
# Erzeugt die Python-Stubs aus proto/ nach src/verse_cockpit/gen/.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
OUT=src/verse_cockpit/gen
rm -rf "$OUT"
mkdir -p "$OUT"
"$PY" -m grpc_tools.protoc -I proto \
  --python_out="$OUT" --pyi_out="$OUT" --grpc_python_out="$OUT" \
  proto/sc/game/telemetry/v1/api.proto proto/sc/game/telemetry/v1/types.proto
echo "Stubs erzeugt in $OUT"
