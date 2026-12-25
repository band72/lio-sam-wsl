# LIO-SAM Studio user guide

See also: [findings](findings.md) · [future expansion](future.md) · [project page](../README.md)

## Install

You need Windows 11 (or Windows 10 22H2) with WSL 2.4.8 or later, and 10 GB free. Check with `wsl --version`. Without WSL, run
`wsl --install --no-distribution` as administrator and restart; to update it, run `wsl --update`.

Put `lio-sam-studio-<version>.wsl`, its `.sha256`, `install.ps1` and the `launcher` files in one folder, then in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Run it again with a newer `.wsl` to update. Uninstall in **Settings > Apps > LIO-SAM Studio**.

## Make a map

1. Open **LIO-SAM Studio** from the Start menu, then **Survey Processing**.
2. **Open recording…** lists the recordings in your Downloads folder and in the folders below it. For another place, use the buttons
   at the top or paste a path such as `D:\bags`. Recordings in red cannot be used; select one to see why. A ROS 1 recording is
   converted first, once; **Stop** cancels that.
3. Choose a **Configuration** that fits the lidar; `params_ouster64_own_imu.yaml` is for an Ouster with 64 channels and its
   built-in IMU, `params_ouster64.yaml` for one with a MicroStrain IMU, `params_kitti.yaml` for KITTI's raw recordings only, the others for a Velodyne with 16 channels. **Edit** shows the whole
   file as text; the **Advanced** tab is a form for it.
4. **Start SLAM**. RViz shows the map growing.
5. When playback has finished and RViz has stopped moving, **Save Map & Convert**.

Maps are in `Documents\LIO-SAM\maps`, settings in `Documents\LIO-SAM\config`.

**Playback speed** is 0.4 by default, so a 10-minute recording takes 25 minutes. Faster playback can lose scans, which ruins the
map; try it only on short recordings.

## Tune the map

The **Advanced** tab has the settings of the chosen **Configuration**, each with what it does.

1. **Fill in from** a preset: survey grade, or medium accuracy, slow or fast. It leaves the lidar and IMU settings alone.
2. Change values. An orange dot marks what is not saved yet; a red message says what cannot work.
3. **Start SLAM** on the Map tab uses the values as shown, saved or not. LIO-SAM reads them when it starts: press **Stop**, then
   **Start SLAM** to try new ones.
4. Each map's folder has a `params.yaml` with the settings it was made with, so runs can be compared.
5. **Save** changes the configuration, **Save as** makes a new one. **Fill in from > As installed** brings back the original values.

| To | Try |
|---|---|
| Suit the place | `odometrySurfLeafSize` and `mappingSurfLeafSize` 0.4, `mappingCornerLeafSize` 0.2 outdoors; half of that indoors |
| Keep up with the recording | `surroundingkeyframeAddingDistThreshold` 1.0; `downsampleRate` 2 with 64 channels or more; larger leaf sizes; or a lower playback speed |
| Join a path that returns to its start | `historyKeyframeSearchRadius` larger than the drift |
| Undo a wrong loop that bends the map | a smaller `historyKeyframeFitnessScore` |

Change one thing at a time. The GPS and landmark settings have no effect, because the app does not play GPS. The few settings that
are not in the form are listed at its end.

## Without the app

```powershell
lio-sam-slam D:\bags\site1 --config params_ouster64.yaml --las
```

It prints where the map is and fails with a message if something is wrong. `lio-sam-slam --help` lists the options.

## What recordings work

- **ROS 1** `.bag` files: the app offers to convert them once when you open them. It needs about as much free space as the
  recording, and picks the settings if it knows the lidar and IMU.
- **ROS 2** recordings (`.mcap` or `.db3`, with their folder).

The lidar data must have `ring` and `time` (Velodyne) or `t` (Ouster) for each point; raw driver packets do not work.
Without those times it runs, but drifts unless the points were already corrected for motion, as in KITTI. If a recording
has several lidars or IMUs, choose them in a terminal with `wsl -d LIO-SAM-Studio lio-sam-import`; `--help` shows how.

**IMU without orientation** (6-axis, such as the one inside an Ouster): set `imuHasOrientation: false` in the settings.
`params_ouster64_own_imu.yaml` is ready for an Ouster with 64 channels and its own IMU. For any other IMU, `extrinsicRot` and
`extrinsicTrans` must say how it is mounted on the lidar. Keep still for the first few seconds of a recording.

For recordings that do not work here, try [lio-sam-win](https://github.com/band72/lio-sam-win), which needs no WSL.

## Accuracy

LIO-SAM-V2 does not give exactly the same map twice, because its programs run at the same time and exchange messages.
Compare the map with control before using it for survey work. More detail: [findings](findings.md#accuracy).

| Recording | Result |
|---|---|
| Simulated room, 30 s | path within about 6 cm, typically 1 cm |
| LIO-SAM's `campus_small_dataset`, a 545 m path with a VLP-16 | typically 0.30 m from GPS, at most 1.7 m, in both of two runs, which differ by at most 0.3 m; as good as lio-sam-offline |
| KITTI `2011_09_30_drive_0028`, a 4.2 km drive | typically 2.6 m from GPS, at most 8.3 m, in both of two runs, after fitting the map onto the GPS track. Leaves out 85-125 s, where the GPS is wrong: its height falls almost 80 m in 10 s |
| A 6-minute recording with an Ouster OS1-64 and its own IMU | **not usable**: heights wander by tens of metres, and the map differs from lio-sam-offline's by 60 m |

## Problems

| | |
|---|---|
| No window appears | WSLg must be on: remove `guiApplications=false` from `%UserProfile%\.wslconfig`, then `wsl --update` and `wsl --shutdown` |
| RViz is black or crashes | Run `wsl -d LIO-SAM-Studio`, then `LIBGL_ALWAYS_SOFTWARE=1 lio-sam-studio` to draw without the graphics card |
| Out of memory | WSL uses half of the PC's memory. Set `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then `wsl --shutdown` |
| Reading from `C:` or `D:` is slow | Copy the recording to `\\wsl.localhost\LIO-SAM-Studio\home\lio`. Files there are deleted when LIO-SAM Studio is updated or uninstalled |
| Anything else | `~/.local/state/lio-sam-studio/studio.log` inside the distro, or `log.txt` beside a map made with `lio-sam-slam` |
