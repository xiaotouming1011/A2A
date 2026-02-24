#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

# Prefer conda env A2A if available.
if command -v conda >/dev/null 2>&1; then
  if conda env list | awk '{print $1}' | grep -qx "A2A"; then
    conda run -n A2A pip install -r requirements.txt >/dev/null
    exec conda run --no-capture-output -n A2A uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
  fi
fi

# Fallback to local venv.
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
. .venv/bin/activate
pip install -r requirements.txt >/dev/null
exec uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
