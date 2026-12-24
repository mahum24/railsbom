#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
railsbom run 2>&1 | tee run.log
python scripts/make_readme.py 2>&1 | tee readme.log
