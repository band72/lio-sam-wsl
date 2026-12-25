#!/usr/bin/env python3
"""Compare the path of a map with the truth.   usage: check_path.py MAP_FOLDER truth.csv [--max METRES]"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "/opt/lio-sam/scripts")
from pcd_to_las import read_pcd  # noqa: E402


def errors(path, truth):
    """Distances between two paths after the best rotation and shift: LIO-SAM starts its map at its own origin."""
    a, b = path - path.mean(0), truth - truth.mean(0)
    u, _, vt = np.linalg.svd(b.T @ a)
    rotation = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt
    return np.linalg.norm(b - a @ rotation.T, axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("truth", type=Path)
    parser.add_argument("--max", type=float, default=0.15, help="largest error allowed, in metres")
    args = parser.parse_args()
    poses = read_pcd(args.map / "transformations.pcd")
    truth = np.loadtxt(args.truth, delimiter=",")
    path = np.column_stack([poses["x"], poses["y"], poses["z"]]).astype(float)
    expected = np.column_stack([np.interp(poses["time"], truth[:, 0], truth[:, i]) for i in (1, 2, 3)])
    e = errors(path, expected)
    length = np.linalg.norm(np.diff(expected, axis=0), axis=1).sum()
    points = len(read_pcd(args.map / "GlobalMap.pcd"))
    print(f"{len(e)} keyframes over {length:.1f} m, {points:,} points; path error median {np.median(e):.3f} m, max {e.max():.3f} m")
    if length < 10 or points < 10_000:
        sys.exit("FAILED: the map covers too little of the recording")
    if e.max() > args.max:
        sys.exit(f"FAILED: the path is off by more than {args.max} m")
    print("ok")


if __name__ == "__main__":
    main()
