#!/bin/bash
# Runs inside the image as its user: tests the settings, maps two simulated recordings and checks the paths. About two minutes.
# The second is a ROS 1 recording whose IMU has no orientation, so it also tests lio-sam-import.
# usage: smoke.sh [FOLDER_WITH_THE_TESTS]
set -euo pipefail
tests="$(cd "${1:-$(dirname "$0")}" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export LIO_SAM_HOME="$work/home with spaces"
source /usr/lib/lio-sam/env.sh
set -u
python3 "$tests/test_params.py"  # without a display, only the settings files
python3 "$tests/test_recordings.py"  # and only finding and checking recordings
python3 "$tests/test_import.py" "$LIO_SAM_ROOT/scripts" "$LIO_SAM_ROOT/config"
python3 "$tests/test_late_imu.py" "$LIO_SAM_CONFIG_DIR/params.yaml"

python3 "$tests/make_test_bag.py" "$work/test" --seconds 30
/usr/local/bin/lio-sam-slam "$work/test/bag" --out "$work/map" --rate 1.0 --ply --las
python3 "$tests/check_path.py" "$work/map" "$work/test/truth.csv"
ls -l "$work/map"

python3 "$tests/make_test_bag.py" "$work/old" --seconds 30 --ros1
/usr/local/bin/lio-sam-import "$work/old/old.bag" -o "$work/imported" | grep -v PROGRESS
sed -e 's/imuHasOrientation: true/imuHasOrientation: false/' \
    -e '/extrinsicRot:/,/\]/c\    extrinsicRot: [-1.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, 1.0]' "$LIO_SAM_CONFIG_DIR/params.yaml" > "$work/6axis.yaml"
/usr/local/bin/lio-sam-slam "$work/imported" --config "$work/6axis.yaml" --out "$work/map2" --rate 1.0
python3 "$tests/check_path.py" "$work/map2" "$work/old/truth.csv"
