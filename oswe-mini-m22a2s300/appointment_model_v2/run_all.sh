#!/usr/bin/env bash
# Run the full project test suite and save artifacts
./run_tests.sh || true
python collect_results.py