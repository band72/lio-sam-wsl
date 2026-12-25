#!/usr/bin/env python3
"""Write a simulated recording with a known path: a VLP-16 and an IMU moving through a room.

usage: make_test_bag.py FOLDER [--seconds S] [--ros1]     writes FOLDER/bag and FOLDER/truth.csv (t,x,y,z)

With --ros1 it is a ROS 1 recording, FOLDER/old.bag, whose IMU has no orientation and is mounted half a turn from the
lidar, like the one inside an Ouster.

Every lidar point is measured from where the sensor is at that instant, as on a real scanner, so the test also
covers how LIO-SAM corrects for motion during a scan.
"""
import argparse
from pathlib import Path

import numpy as np
from rosbags.rosbag1 import Writer as Ros1Writer
from rosbags.rosbag2 import Writer
from rosbags.typesys import Stores, get_typestore

GRAVITY, REST, RADIUS, PERIOD = 9.80511, 3.0, 4.0, 24.0
WALLS = np.array([[-12.0, 12.0], [-9.0, 9.0], [-1.5, 4.0]])
PILLARS = [(7, 5, .4), (-8, 3, .6), (3, -7, .3), (-5, -6.5, .5), (0.5, 7.5, .35), (0, 0, .5)]
T0 = 1_700_000_000


def motion(t):
    """Position, yaw, acceleration and yaw rate: still for REST seconds, then easing into a circle."""
    s = np.maximum(np.asarray(t, float) - REST, 0)
    w, ease = 2 * np.pi / PERIOD, 4.0
    r = np.minimum(s / ease, 1)
    angle = w * np.where(s < ease, ease * (r**3 - r**4 / 2), s - ease / 2)
    rate = w * np.where(s < ease, 3 * r**2 - 2 * r**3, 1)
    change = w * np.where(s < ease, (6 * r - 6 * r**2) / ease, 0)
    c, n = np.cos(angle), np.sin(angle)
    position = np.stack([RADIUS * c, RADIUS * n, 0 * angle], -1)
    accel = RADIUS * np.stack([-change * n - rate**2 * c, change * c - rate**2 * n, 0 * angle], -1)
    return position, angle + np.pi / 2, accel, rate


def scan(start, rng):
    column, ring = [a.ravel() for a in np.meshgrid(np.arange(1800), np.arange(16), indexing="ij")]
    t = 0.1 * column / 1800
    position, yaw, _, _ = motion(start + t)
    beam, up = -2 * np.pi * column / 1800 + 1e-4, np.radians(-15 + 2 * ring)
    local = np.stack([np.cos(up) * np.cos(beam), np.cos(up) * np.sin(beam), np.sin(up)], -1)
    d = np.stack([np.cos(up) * np.cos(beam + yaw), np.cos(up) * np.sin(beam + yaw), np.sin(up)], -1)
    with np.errstate(divide="ignore"):
        hit = np.min([np.where(d[:, i] > 0, WALLS[i, 1] - position[:, i], WALLS[i, 0] - position[:, i]) / d[:, i]
                      for i in range(3)], axis=0)
    flat = np.hypot(d[:, 0], d[:, 1])
    for x, y, radius in PILLARS:
        px, py = x - position[:, 0], y - position[:, 1]
        along, off = (px * d[:, 0] + py * d[:, 1]) / flat, (px * d[:, 1] - py * d[:, 0]) / flat
        inside = (np.abs(off) < radius) & (along > 0)
        near = (along - np.sqrt(np.maximum(radius**2 - off**2, 0))) / flat
        hit = np.where(inside, np.minimum(hit, near), hit)
    hit = hit + rng.normal(0, 0.01, len(hit))
    out = np.zeros(len(hit), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("intensity", "<f4"), ("ring", "<u2"), ("time", "<f4")])
    out["x"], out["y"], out["z"] = (local * hit[:, None]).T
    out["intensity"], out["ring"], out["time"] = 50, ring, t
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--ros1", action="store_true")
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    rng = np.random.default_rng(1)
    store = get_typestore(Stores.ROS1_NOETIC if args.ros1 else Stores.ROS2_JAZZY)
    T = store.types
    Cloud, Field, Imu = T["sensor_msgs/msg/PointCloud2"], T["sensor_msgs/msg/PointField"], T["sensor_msgs/msg/Imu"]
    Vector, Quaternion = T["geometry_msgs/msg/Vector3"], T["geometry_msgs/msg/Quaternion"]

    def header(t):
        ns = round(t * 1e9)
        extra = {"seq": 0} if args.ros1 else {}
        return T["std_msgs/msg/Header"](**extra, stamp=T["builtin_interfaces/msg/Time"](sec=T0 + ns // 10**9, nanosec=ns % 10**9), frame_id="lidar_link")

    messages = [(t, "imu") for t in np.arange(0, args.seconds, 0.005)]
    messages += [(t + 0.1, "cloud") for t in np.arange(0.1, args.seconds - 0.2, 0.1)]  # sent when the scan is complete
    zero = np.zeros(9)
    serialize = store.serialize_ros1 if args.ros1 else store.serialize_cdr
    with Ros1Writer(args.folder / "old.bag") if args.ros1 else Writer(args.folder / "bag", version=8) as bag:
        clouds = bag.add_connection("/velodyne_points" if args.ros1 else "/points_raw", Cloud.__msgtype__, typestore=store)
        imus = bag.add_connection("/imu/data_raw" if args.ros1 else "/imu_correct", Imu.__msgtype__, typestore=store)
        for t, kind in sorted(messages):
            stamp = T0 * 10**9 + round(t * 1e9)
            if kind == "imu":
                _, yaw, a, rate = motion(t)
                c, s = np.cos(yaw), np.sin(yaw)
                force = np.array([c * a[0] + s * a[1], -s * a[0] + c * a[1], GRAVITY]) + rng.normal(0, 0.02, 3)
                turn = np.array([0, 0, rate]) + rng.normal(0, 0.001, 3)
                q = Quaternion(x=0.0, y=0.0, z=float(np.sin(yaw / 2)), w=float(np.cos(yaw / 2)))
                if args.ros1:
                    q, force, turn = Quaternion(x=0.0, y=0.0, z=0.0, w=0.0), force * [-1, -1, 1], turn * [-1, -1, 1]
                m = Imu(header=header(t), orientation=q,
                        orientation_covariance=zero, angular_velocity=Vector(*map(float, turn)), angular_velocity_covariance=zero,
                        linear_acceleration=Vector(*map(float, force)), linear_acceleration_covariance=zero)
                bag.write(imus, stamp, serialize(m, Imu.__msgtype__))
            else:
                p = scan(t - 0.1, rng)
                fields = [Field(name=n, offset=p.dtype.fields[n][1], datatype=4 if n == "ring" else 7, count=1) for n in p.dtype.names]
                m = Cloud(header=header(t - 0.1), height=1, width=len(p), fields=fields, is_bigendian=False, point_step=p.itemsize,
                          row_step=p.nbytes, data=np.frombuffer(p.tobytes(), np.uint8), is_dense=True)
                bag.write(clouds, stamp, serialize(m, Cloud.__msgtype__))
    t = np.arange(0, args.seconds, 0.01)
    np.savetxt(args.folder / "truth.csv", np.column_stack([T0 + t, motion(t)[0]]), delimiter=",", fmt="%.6f")
    print(f"wrote {sum(k == 'cloud' for _, k in messages)} scans and {sum(k == 'imu' for _, k in messages)} IMU samples")


if __name__ == "__main__":
    main()
