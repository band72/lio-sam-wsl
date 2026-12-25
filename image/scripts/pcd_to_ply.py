#!/usr/bin/env python3
"""Convert a LIO-SAM PCD map to a binary PLY.   usage: pcd_to_ply.py INPUT.pcd OUTPUT.ply"""
import sys

import numpy as np

from pcd_to_las import read_pcd


def write_ply(path, points):
    names = [n for n in ("x", "y", "z", "intensity") if n in points.dtype.names]
    out = np.empty(len(points), dtype=[(n, "<f4") for n in names])
    for n in names:
        out[n] = points[n]
    with open(path, "wb") as f:
        f.write(("ply\nformat binary_little_endian 1.0\n" f"element vertex {len(out)}\n"
                 + "".join(f"property float {n}\n" for n in names) + "end_header\n").encode())
        out.tofile(f)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    write_ply(sys.argv[2], read_pcd(sys.argv[1]))
