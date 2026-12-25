#!/usr/bin/env python3
"""Play a ROS 2 recording into LIO-SAM without losing messages.

usage: play_bag.py BAG PARAMS.yaml [--rate R] [--seconds S]

Checks first that the recording has the lidar and IMU topics named in PARAMS.yaml, then runs `ros2 bag play`
with reliable, deep queues for those two topics.
"""
import argparse
import os
import sys
import tempfile

import yaml

CLOUD, IMU = "sensor_msgs/msg/PointCloud2", "sensor_msgs/msg/Imu"


def topics_from_params(path):
    with open(path, encoding="utf-8") as f:
        params = yaml.safe_load(f)["/**"]["ros__parameters"]
    return {name if name.startswith("/") else "/" + name: kind
            for name, kind in ((params["pointCloudTopic"], CLOUD), (params["imuTopic"], IMU))}


def check_topics(wanted, present):
    """Returns what is wrong with a recording whose topics are `present` ({name: type}), or None."""
    problems = []
    for name, kind in wanted.items():
        if present.get(name) != kind:
            same = sorted(t for t, k in present.items() if k == kind)
            what = "lidar" if kind == CLOUD else "IMU"
            hint = f"it has {', '.join(same)}; put the right one in the settings file" if same else f"it has no {kind} topic"
            problems.append(f"no {what} topic {name} in this recording: {hint}")
    return "\n".join(problems) or None


def bag_topics(bag):
    import rosbag2_py
    info = rosbag2_py.Info().read_metadata(bag, "")
    return {t.topic_metadata.name: t.topic_metadata.type for t in info.topics_with_message_count if t.message_count}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bag")
    parser.add_argument("params")
    parser.add_argument("--rate", type=float, default=0.4, help="1.0 is real time; too fast loses scans (default 0.4)")
    parser.add_argument("--seconds", type=float, help="play only the first S seconds of the recording")
    args = parser.parse_args()

    wanted = topics_from_params(args.params)
    try:
        present = bag_topics(args.bag)
    except Exception as e:  # rosbag2 raises bare RuntimeErrors
        sys.exit(f"error: cannot read {args.bag}: {e}")
    problem = check_topics(wanted, present)
    if problem:
        sys.exit("error: " + problem)

    # The player reads this file once at startup; it is tiny and left for /tmp's cleanup.
    with tempfile.NamedTemporaryFile("w", prefix="lio-sam-qos-", suffix=".yaml", delete=False) as f:
        yaml.safe_dump({name: {"history": "keep_last", "depth": 2000 if kind == IMU else 100, "reliability": "reliable",
                               "durability": "volatile"} for name, kind in wanted.items()}, f)
    command = ["ros2", "bag", "play", args.bag, "--clock", "--rate", str(args.rate), "--disable-keyboard-controls",
               "--qos-profile-overrides-path", f.name, "--topics", *wanted]
    if args.seconds:
        command += ["--playback-duration", str(args.seconds)]
    sys.stdout.flush()
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
