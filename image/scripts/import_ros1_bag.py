#!/usr/bin/env python3
"""Convert a ROS 1 recording into a ROS 2 recording that LIO-SAM can play.

usage: import_ros1_bag.py INPUT.bag [-o OUTPUT_FOLDER] [--lidar TOPIC] [--imu TOPIC]

Copies the lidar and the IMU to /points_raw and /imu_correct, and writes the name of the settings file that fits to
OUTPUT_FOLDER/lio_sam_settings.txt, if there is one. An Ouster with a MicroStrain IMU is handed to
convert_ros1_bag.py, which also matches their clocks and axes. Prints "PROGRESS <pct>" lines for the app.
"""
import argparse
import os
import shutil
import signal
import sys
import time

import numpy as np
from rosbags.rosbag1 import Reader
from rosbags.rosbag2 import Writer
from rosbags.typesys import Stores, get_typestore

import convert_ros1_bag

CLOUD, IMU = "sensor_msgs/msg/PointCloud2", "sensor_msgs/msg/Imu"


class ImportFailed(Exception):
    pass


def log(message):
    print(message, flush=True)


def choose(topics, kind, wanted, option):
    """The topic to use from {name: (type, count)}: the wanted one, LIO-SAM's usual one, or the only one of its kind."""
    found = sorted(name for name, (type_, count) in topics.items() if type_ == kind and count)
    what = "lidar" if kind == CLOUD else "IMU"
    if wanted:
        if wanted not in found:
            raise ImportFailed(f"no {what} topic {wanted}; the recording has {', '.join(found) or 'none'}")
        return wanted
    if not found:
        raise ImportFailed(f"the recording has no {what} data ({kind}). Raw packets from a driver must be converted to points first")
    usual = "/points_raw" if kind == CLOUD else "/imu_correct"
    if usual in found:
        return usual
    if len(found) > 1:
        raise ImportFailed(f"the recording has several {what} topics: {', '.join(found)}. Choose one with lio-sam-import {option} TOPIC")
    return found[0]


def describe_cloud(cloud):
    """The kind of lidar, from the names of the fields of a point. Fails if LIO-SAM cannot use the points."""
    names = {f.name for f in cloud.fields}
    if "ring" not in names:
        raise ImportFailed(f"the lidar points have no 'ring', which LIO-SAM needs; they have {', '.join(sorted(names))}")
    if not names & {"t", "time"}:
        log("WARNING: the lidar points have no time ('t' or 'time'). The map will drift unless the points were already corrected "
            "for the lidar's motion, as in the KITTI dataset.")
    if not cloud.is_dense:
        raise ImportFailed("the lidar data contains empty points (is_dense is false), which LIO-SAM refuses")
    return "ouster" if "t" in names else "velodyne"


def rings(cloud):
    field = next(f for f in cloud.fields if f.name == "ring")
    size = {1: 1, 2: 1, 3: 2, 4: 2}[field.datatype]
    points = np.frombuffer(cloud.data, np.uint8).reshape(-1, cloud.point_step)
    values = points[:, field.offset:field.offset + size].copy().view({1: "u1", 2: "<u2"}[size])
    return int(values.max()) + 1


def has_orientation(imu):
    q = imu.orientation
    return imu.orientation_covariance[0] != -1 and np.linalg.norm([q.x, q.y, q.z, q.w]) > 0.1


def settings_for(lidar, channels, columns, oriented, same_device, timed, imu_frame):
    # The mounting in this file is that of KITTI's car, so it must not be taken for another recording's.
    if lidar == "velodyne" and channels == 64 and oriented and not timed and imu_frame.strip("/") == "imu_enu_link":
        return "params_kitti.yaml"
    if lidar == "ouster" and channels == 64 and columns == 1024 and not oriented and same_device:
        return "params_ouster64_own_imu.yaml"
    if lidar == "velodyne" and channels == 16 and oriented:
        return "params.yaml"
    return None


def convert(path, out, lidar_topic, imu_topic):
    ros1, ros2 = get_typestore(Stores.ROS1_NOETIC), get_typestore(Stores.ROS2_JAZZY)
    with Reader(path) as reader:
        topics = {name: (t.msgtype, t.msgcount) for name, t in reader.topics.items()}
        if not lidar_topic and not imu_topic and {convert_ros1_bag.CLOUD_IN, convert_ros1_bag.IMU_IN, convert_ros1_bag.OS_IMU} <= set(topics):
            return None
        chosen = {choose(topics, CLOUD, lidar_topic, "--lidar"): "/points_raw", choose(topics, IMU, imu_topic, "--imu"): "/imu_correct"}
        connections = [c for c in reader.connections if c.topic in chosen]

        first = {}
        for c, _, raw in reader.messages(connections=connections):
            if c.msgtype not in first:
                first[c.msgtype] = ros1.deserialize_ros1(raw, c.msgtype)
                if len(first) == 2:
                    break
        if len(first) < 2:
            raise ImportFailed("the lidar or the IMU has no messages")
        cloud, imu = first[CLOUD], first[IMU]
        lidar, channels, oriented = describe_cloud(cloud), rings(cloud), has_orientation(imu)
        rename = any(f.name == "ambient" for f in cloud.fields)  # what newer Ouster drivers call 'noise'
        in_lidar_frame = cloud.header.frame_id.strip("/").endswith("lidar")
        same_device = in_lidar_frame and imu.header.frame_id.strip("/") == cloud.header.frame_id.strip("/")[:-5] + "imu"
        for old, new in chosen.items():
            log(f"{old} -> {new}")
        log(f"{lidar} lidar with {channels} channels; IMU {'with' if oriented else 'without'} orientation")

        begin, length, last, count = reader.start_time, reader.duration or 1, -1, {CLOUD: 0, IMU: 0}
        with Writer(out, version=8) as writer:
            to = {t: writer.add_connection(chosen[next(c.topic for c in connections if c.msgtype == t)], t, typestore=ros2) for t in (CLOUD, IMU)}
            for c, t, raw in reader.messages(connections=connections):
                if rename and c.msgtype == CLOUD:
                    m = ros1.deserialize_ros1(raw, CLOUD)
                    for f in m.fields:
                        if f.name == "ambient":
                            object.__setattr__(f, "name", "noise")
                    data = ros2.serialize_cdr(m, CLOUD)
                else:
                    data = ros2.ros1_to_cdr(raw, c.msgtype)
                writer.write(to[c.msgtype], t, data)
                count[c.msgtype] += 1
                percent = int(100 * (t - begin) / length)
                if percent != last:
                    log(f"PROGRESS {percent}")
                    last = percent
    log(f"Wrote {count[CLOUD]} scans and {count[IMU]} IMU samples to {out}")
    settings = settings_for(lidar, channels, cloud.width if cloud.height > 1 else 0, oriented, same_device,
                            any(f.name in ("t", "time") for f in cloud.fields), imu.header.frame_id)
    if not settings:
        log(f"No ready-made settings fit. Copy the closest file and set sensor: {lidar}, N_SCAN: {channels}, Horizon_SCAN, "
            f"imuHasOrientation: {'true' if oriented else 'false'}, and extrinsicRot/extrinsicTrans for how the IMU is mounted.")
    return settings or ""


def main():
    parser = argparse.ArgumentParser(prog="lio-sam-import", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bag")
    parser.add_argument("-o", "--output", help="default: INPUT_ros2 beside the input")
    parser.add_argument("--lidar", help="lidar topic, if there are several")
    parser.add_argument("--imu", help="IMU topic, if there are several")
    args = parser.parse_args()
    out = args.output or os.path.splitext(args.bag)[0] + "_ros2"
    if os.path.exists(out):
        sys.exit(f"ERROR: {out} already exists")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("ERROR: cancelled"))  # so that the clean-up below also runs then
    started = time.time()
    try:
        settings = convert(args.bag, out, args.lidar, args.imu)
        if settings is None:
            sys.argv = [sys.argv[0], args.bag, "-o", out]
            if convert_ros1_bag.main():
                raise ImportFailed("see above")
            settings = "params_ouster64.yaml"
    except BaseException as e:
        shutil.rmtree(out, ignore_errors=True)  # made by this run; an incomplete recording would look like a good one
        if isinstance(e, ImportFailed):
            sys.exit(f"ERROR: {e}")
        raise
    if settings:
        with open(os.path.join(out, "lio_sam_settings.txt"), "w", encoding="utf-8") as f:
            f.write(settings + "\n")
        log(f"Settings: {settings}")
    log(f"Done in {(time.time() - started) / 60:.1f} min")


if __name__ == "__main__":
    main()
