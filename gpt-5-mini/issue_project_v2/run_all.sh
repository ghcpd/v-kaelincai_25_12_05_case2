#!/usr/bin/env bash
set -e
rm -rf results logs
mkdir -p results logs
./run_tests.sh | tee logs/test_run.txt
echo '{"status": "done"}' > results/results_post.json
