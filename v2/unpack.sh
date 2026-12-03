#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
cat data/v2-data.tgz.part-* | tar xzf -
echo "restored v2/build and run results"
