#!/usr/bin/env bash
rm -rf results logs
mkdir -p results logs
pytest -q --maxfail=1 --disable-warnings
