#!/usr/bin/env python3
"""Checks that imuPreintegration survives IMU positions that are older than the last mapped scan, as on a slow machine.

usage: test_late_imu.py PARAMS.yaml        (in a shell with ROS 2 and LIO-SAM set up; a few seconds)
"""
import os
import subprocess
import sys
import time

os.environ["ROS_DOMAIN_ID"] = str(1 + os.getpid() % 100)  # its own ROS 2 channel
import rclpy  # noqa: E402
from ament_index_python.packages import get_package_prefix  # noqa: E402
from nav_msgs.msg import Odometry  # noqa: E402

program = os.path.join(get_package_prefix("lio_sam"), "lib/lio_sam/lio_sam_imuPreintegration")
process = subprocess.Popen([program, "--ros-args", "--params-file", sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
rclpy.init()
node = rclpy.create_node("test_late_imu")
lidar = node.create_publisher(Odometry, "lio_sam/mapping/odometry", 100)
imu = node.create_publisher(Odometry, "odometry/imu_incremental", 100)
got = []
node.create_subscription(Odometry, "odometry/imu", lambda m: got.append(m.header.stamp.sec), 100)


def wait(done, seconds):
    end = time.monotonic() + seconds
    while not done() and process.poll() is None and time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.05)


def send(publisher, second):
    message = Odometry()
    message.header.stamp.sec = second
    message.header.frame_id = "odom"
    message.pose.pose.orientation.w = 1.0
    publisher.publish(message)
    wait(lambda: False, 0.3)


try:
    wait(lambda: lidar.get_subscription_count() and imu.get_subscription_count() and node.count_publishers("odometry/imu"), 20)
    wait(lambda: False, 0.5)
    send(lidar, 100)
    send(imu, 101)
    send(lidar, 200)
    send(imu, 150)  # late
    send(imu, 151)
    send(imu, 201)
    wait(lambda: 201 in got, 5)
    if process.poll() is not None:
        sys.exit(f"error: imuPreintegration stopped, exit code {process.returncode}")
    if got != [101, 201]:
        sys.exit(f"error: expected positions for 101 and 201, got {got}")
    print("late IMU: passed")
finally:
    process.kill()
