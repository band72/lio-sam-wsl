# Findings

What was measured and learned while building LIO-SAM Studio for WSL, December 2026. All on one PC: Windows 11 (26200),
WSL 2.6.3, 16 processor threads, LIO-SAM-V2 `80252e9` with [our patches](../patches/README.md), playback at 0.4x unless noted.

[Accuracy](#accuracy) · [Lost data](#lost-data-ruins-maps) · [IMUs](#imus-without-orientation) · [Recordings](#recordings) ·
[Settings](#settings-that-do-nothing-here) · [WSL](#wsl) · [Not known](#not-known-or-not-tested)

## Accuracy

Distance between the path and GPS, after fitting one onto the other. Ordinary GPS is itself only good to about a metre, so
none of this shows survey-grade accuracy.

| Recording | Program | Median | 95% | Largest |
|---|---|---|---|---|
| Campus, VLP-16, 545 m (horizontal) | **this app**, default settings | **0.30 m** | 0.76 m | 1.73 m |
| | **this app**, keyframes 1 m apart | **0.30 m** | 0.73 m | 1.72 m |
| | lio-sam-offline, keyframes 1 m apart | 0.31 m | 0.67 m | 1.63 m |
| | LIO-SAM-V2 before, three runs | 4.2, 8.2, 9.9 m | 14-36 m | 16-43 m |
| KITTI `2011_09_30_drive_0028`, 4.2 km (3D) | this app, two runs, without 85-125 s | 2.6, 2.6 m | 5.0, 4.9 m | 8.0, 8.3 m |
| | this app, two runs, whole drive | 3.2, 3.1 m | 12.8, 12.4 m | 58.9, 59.0 m |

- **Campus** is LIO-SAM's `campus_small_dataset`. Our two maps differ by at most 0.28 m; the three earlier ones differed by 17 m
  or more from each other. The figures for lio-sam-offline and LIO-SAM-V2 come from paths stored in lio-sam-offline, scored the same way.
- **KITTI**: between 85 and 125 s the GPS is wrong, not the map. Its height goes from 124 to over 160 and down to 98 m in
  about 20 s, at 10 m/s. Both runs mapped 5,159 of 5,177 scans, with the values in `params_kitti.yaml`.
- **Simulated room**, 30 s, true path known: median 1 cm, largest 6 cm, for both a 9-axis and a 6-axis IMU.

## Lost data ruins maps

LIO-SAM is several programs that exchange messages. As it came, scans and IMU samples were dropped when a program was busy.
Patch 0001 makes the queues between them deep and reliable, and playback does the same. The campus results went from
4-10 m to 0.3 m, with 4,039 of 4,043 scans mapped. This is the likely reason, but it was not tested on its own: the earlier runs
already had reliable queues in part.

Playback faster than the PC can follow loses data again. 0.4x is safe on this PC, which was mostly idle at that speed. At 1.0x
the simulated recording gives 242 keyframes here, 203 on GitHub's smaller machine and 147 here when limited to 2 threads.

A PC that falls behind could also **crash** the IMU program: LIO-SAM read from an empty queue when all IMU data was older than the
latest lidar position. This happened once on GitHub. Patch 0005 fixes it, and `tests/test_late_imu.py` checks it.

LIO-SAM-V2 also ignored the `sensor` setting and always assumed an Ouster, so it could not read Velodyne recordings. Patch 0001 fixes that.

## IMUs without orientation

LIO-SAM needs roll, pitch and heading from the IMU; a 6-axis IMU, such as the one inside an Ouster, gives none. Patch 0003 works
out roll and pitch from gravity and the gyroscope, as lio-sam-offline does.

- Correct on the simulated recording: 1 cm.
- **Not usable yet on the one real recording tried**, `58_new.bag` (Ouster OS1-64, own IMU, 6 minutes). 3,463 of 3,467 scans were
  mapped, but heights wander by tens of metres and the map is 60 m (median) from lio-sam-offline's, which does not agree with itself
  either: 18 m between the whole recording and a part of it.
- Ruled out there: lost scans and a clock offset between lidar and IMU. The gyroscope also agrees with the IMU being mounted half a turn from the lidar.
- It has no GPS, so nothing shows which map is closer. The cause is unknown.

## Recordings

| Recording | Works | Note |
|---|---|---|
| Velodyne, 9-axis IMU (campus) | yes | imported in 20 s, settings chosen automatically |
| KITTI raw as a ROS 1 bag | yes | points have no times, but are already corrected for motion |
| Ouster with its own IMU | runs | map not usable, see above |
| `b3-2016-04-05-14-14-00.bag`, two lidars | choose one | the importer refuses until told which with `--lidar` |
| Raw Velodyne packets | no | must be converted to points first |

## Settings that do nothing here

Found by reading the code, for whoever tunes a map:

- **All GPS settings**: the app plays only the lidar and the IMU, and the import keeps only those.
- **`surroundingKeyframeSize`**: its only use is in code that is commented out.
- **`surfThreshold`**: almost nothing, because every point that is not an edge is used as a surface.
- **`savePCD`** deletes the folder it saves to. The app saves maps in its own way; leave it off.

ROS stops if a decimal setting is written without a point, such as `1` for `1.0`. The Advanced tab writes them correctly.

## WSL

- WSL's DNS server may not answer over TCP and may hang on the SRV queries `apt` makes, so downloads stall without an error.
  `image/build.sh` avoids both, uses IPv4 and retries with a time limit.
- Mounts made while building spread to the whole distro and can stop it from opening new sessions. The build uses its own private mounts.
- With mirrored networking (`networkingMode=mirrored`), ROS programs that start later cannot find the first one on a channel. The app is
  not affected, because `ros2 launch` is always first; two programs started by hand are. Seen in 8 of 8 tries on this PC.
- A distro is replaced as a whole on update, so maps and settings live in `Documents\LIO-SAM`.
- Files read by Linux must have LF line endings; git on Windows may give them CRLF. The build converts them.
- RViz runs with the graphics card (OpenGL 4.5) through WSLg.

## Not known, or not tested

- Accuracy against surveyed control points
- Why the recording with the Ouster's own IMU drifts
- Whether uninstalling works, and any PC other than the one above
- The app's **Import ROS 1 .bag** button itself; the import program behind it is tested
- Other lidars than 16 and 64 channels

What to do about these: [future expansion](future.md).
