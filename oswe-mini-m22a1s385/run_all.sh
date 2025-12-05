#!/usr/bin/env bash
set -e
# Run tests and collect basic artifacts
mkdir -p results logs
pytest -q --disable-warnings --maxfail=1 > results/results_post.txt || true
cp tests/test_integration.py results/
