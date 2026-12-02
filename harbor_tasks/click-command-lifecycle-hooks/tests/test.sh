#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
cd /tests
python3 -I /tests/grade.py
