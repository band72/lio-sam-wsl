#!/usr/bin/env python3
"""Checks which settings file an imported recording gets.   usage: test_import.py SCRIPTS_FOLDER CONFIG_FOLDER"""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from import_ros1_bag import settings_for  # noqa: E402

KITTI, OWN_IMU, DEFAULT = "params_kitti.yaml", "params_ouster64_own_imu.yaml", "params.yaml"
# lidar, channels, columns, IMU with orientation, IMU and lidar in one device, points with times, name of the IMU's frame
for recording, expected in (
        (("velodyne", 64, 0, True, False, False, "imu_enu_link"), KITTI),
        (("velodyne", 64, 0, True, False, False, "imu_link"), None),  # another car with the same lidar
        (("velodyne", 64, 0, True, False, True, "imu_enu_link"), None),
        (("velodyne", 16, 0, True, False, True, "base_link"), DEFAULT),
        (("velodyne", 16, 0, False, False, True, "imu"), None),
        (("ouster", 64, 1024, False, True, True, "os1_imu"), OWN_IMU),
        (("ouster", 64, 1024, False, False, True, "imu"), None)):
    found = settings_for(*recording)
    assert found == expected, f"{recording}: {found} instead of {expected}"
for name in (KITTI, OWN_IMU, DEFAULT):
    assert (Path(sys.argv[2]) / name).is_file(), f"{name} is not installed"
print("import settings: passed")
