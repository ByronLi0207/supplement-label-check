#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

python -m pytest -q
python examples/run_demo.py --check
python scripts/check_cjk.py
