# patches/

Changes to LIO-SAM-V2, applied in name order by `image/build.sh` to a copy of the commit pinned in `upstream/`.
`upstream/` itself is never changed. Each can be offered to LIO-SAM-V2 as it stands; delete it here once upstream has it.

| Patch | What it does |
|---|---|
| `0001-Honour-the-sensor-setting...` | Reads `sensor:` from the settings file (it was ignored and always Ouster) and makes the queues between the programs deep and reliable, so scans and IMU samples are not lost. Based on lio-sam-offline's `tests/baseline/lio-sam-v2.patch` |
| `0002-Studio-portable-folders...` | LIO-SAM Studio without hard-coded folders and without live recording; a playback speed setting; `rviz:=false` for runs without a display |
| `0003-Accept-IMUs-without...` | `imuHasOrientation: false` works out roll and pitch from gravity and the gyroscope, as lio-sam-offline does; settings for an Ouster 64 with its own IMU; the app imports any ROS 1 recording |
| `0004-Studio-Advanced-tab...` | Tabs in the survey window, the second from the [params plugin](../plugins/params/README.md); runs use the settings as shown, and every map keeps a copy |
| `0005-Do-not-crash...` | imuPreintegration crashed when the IMU fell behind the lidar, mostly on slow PCs |
| `0006-Settings-for-KITTI...` | `params_kitti.yaml`, for KITTI's raw recordings; the import picks it by itself |
| `0007-Studio-open-recordings...` | One button that lists the recordings found, from the [recordings plugin](../plugins/recordings/README.md), converts ROS 1 recordings and checks them before a run |

To change one: clone LIO-SAM-V2 at the pinned commit with `core.autocrlf=false`, `git am` the patches, edit and commit, then
`git format-patch --zero-commit --no-signature -o PATH_TO/patches <pinned commit>`.
