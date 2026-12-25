#!/usr/bin/env python3
"""Checks that the IMU program survives IMU positions that arrive after a newer lidar position, as on a slow or busy PC.

usage: test_late_imu.py PARAMS.yaml     needs ROS 2 and LIO-SAM; about 10 seconds
"""
import os
import subprocess
import sys
import time

os.environ.setdefault("ROS_DOMAIN_ID", str(1 + os.getpid() % 100))  # its own channel; give one each to copies run at once
import rclpy  # noqa: E402
from ament_index_python.packages import get_package_prefix  # noqa: E402
from nav_msgs.msg import Odometry  # noqa: E402

# In WSL with mirrored networking, programs that start later cannot find the first one on a channel. In the app that is
# `ros2 launch`; here it is a placeholder.
first = subprocess.Popen([sys.executable, "-c", "import rclpy; rclpy.init(); n = rclpy.create_node('first'); print(1, flush=True); rclpy.spin(n)"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
first.stdout.readline()
program = os.path.join(get_package_prefix("lio_sam"), "lib/lio_sam/lio_sam_imuPreintegration")
process = subprocess.Popen([program, "--ros-args", "--params-file", sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    rclpy.init()
    node = rclpy.create_node("late_imu_test")
    lidar = node.create_publisher(Odometry, "lio_sam/mapping/odometry", 10)
    imu = node.create_publisher(Odometry, "odometry/imu_incremental", 100)
    received = []
    node.create_subscription(Odometry, "odometry/imu", received.append, 100)

    def send(publisher, seconds):
        m = Odometry()
        m.header.stamp.sec, m.header.stamp.nanosec = int(seconds), int(seconds % 1 * 1e9)
        m.pose.pose.orientation.w = 1.0
        publisher.publish(m)

    def spin(seconds):
        end = time.time() + seconds
        while time.time() < end:
            rclpy.spin_once(node, timeout_sec=0.05)

    end = time.time() + 15
    while not (lidar.get_subscription_count() and imu.get_subscription_count() and node.count_publishers("odometry/imu")):
        if time.time() > end or process.poll() is not None:
            sys.exit(f"FAIL: the IMU program did not start (exit code {process.poll()})")
        spin(0.1)
    spin(2)  # until the program has found this one too
    send(lidar, 100.0)
    spin(0.5)
    for i in range(50):
        send(imu, 99.0 + i * 0.01)
        spin(0.02)
    spin(0.5)
    if process.poll() is not None:
        sys.exit(f"FAIL: the IMU program stopped with exit code {process.returncode} on late IMU positions")
    late = len(received)
    send(imu, 100.5)
    spin(1)
    if late or len(received) != 1:
        sys.exit(f"FAIL: published {late} positions from late IMU data and {len(received) - late} from new; expected 0 and 1")
    print("late IMU data: passed")
finally:
    for p in (process, first):
        p.kill()
        p.wait()
