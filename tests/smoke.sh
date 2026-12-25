#!/bin/bash
# Runs inside the image as its user: makes a simulated recording, maps it and checks the path. About a minute.
# usage: smoke.sh [FOLDER_WITH_THE_TESTS]
set -euo pipefail
tests="$(cd "${1:-$(dirname "$0")}" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export LIO_SAM_HOME="$work/home with spaces"
source /usr/lib/lio-sam/env.sh
set -u
python3 "$tests/make_test_bag.py" "$work/test" --seconds 30
/usr/local/bin/lio-sam-slam "$work/test/bag" --out "$work/map" --rate 1.0 --ply --las
python3 "$tests/check_path.py" "$work/map" "$work/test/truth.csv"
ls -l "$work/map"
