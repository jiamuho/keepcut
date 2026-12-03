#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "Build on an Apple Silicon Mac running macOS 14+; Windows cannot create a native Mac application."
  exit 1
fi
python3.12 -m venv .build-venv
.build-venv/bin/python -m pip install -r packaging/requirements-build.txt
.build-venv/bin/python tools/build_release.py --download-models
