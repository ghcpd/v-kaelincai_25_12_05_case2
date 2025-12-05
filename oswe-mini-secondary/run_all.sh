#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"

mkdir -p logs results

python -m pytest tests -q | tee results/test_summary.txt

echo "Saved summary to results/test_summary.txt"
