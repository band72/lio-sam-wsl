# LIO-SAM Studio user guide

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
2. **Browse** to the recording's folder. Windows drives are under `/mnt`: `D:\bags` is `/mnt/d/bags`.
3. Choose a **Configuration** that fits the lidar; `params_ouster64.yaml` is for an Ouster with 64 channels, the others are for
   a Velodyne with 16. **Edit** changes topics, channels (`N_SCAN`) and the rest as text; the **Advanced** tab is a form for them.
4. **Start SLAM**. RViz shows the map growing.
5. When playback has finished and RViz has stopped moving, **Save Map & Convert**.

Maps are in `Documents\LIO-SAM\maps`, settings in `Documents\LIO-SAM\config`.

**Playback speed** is 0.4 by default, so a 10-minute recording takes 25 minutes. Faster playback can lose scans, which ruins the
map; try it only on short recordings.

## Tune SLAM

The **Advanced** tab has the settings in the chosen **Configuration**, each with what it does.

1. **Fill in from** a preset: survey grade, or medium accuracy, slow or fast. It leaves the lidar and IMU settings alone.
2. Change values. An orange dot marks what is not saved yet; a red message says what cannot work.
3. **Save**, or **Save as** to keep the old settings and start a new file. **As installed** puts back the original values.
4. **Start SLAM** on the Map tab. Changes made while it runs count from the next start.

| Problem | Try |
|---|---|
| Too slow, or scans are lost | Larger leaf sizes, larger keyframe distances, more `numberOfCores`, slower playback |
| Blurred or doubled walls | Smaller leaf sizes, a shorter `lidarMaxRange`, and check the IMU's `extrinsicRot` |
| The path does not close | A larger `historyKeyframeSearchRadius`; if loops are found but refused, a larger `historyKeyframeFitnessScore` |
| A wrong loop bends the map | A smaller `historyKeyframeFitnessScore` or `historyKeyframeSearchRadius` |

Change one thing at a time. LIO-SAM-V2 does not give exactly the same map twice, so small differences may mean nothing.

## Without the app

```powershell
lio-sam-slam D:\bags\site1 --config params_ouster64.yaml --las
```

It prints where the map is and fails with a message if something is wrong. `lio-sam-slam --help` lists the options.

## What recordings work

- **ROS 2** recordings (`.mcap` or `.db3`, with their folder) with a lidar topic that has `ring` and `time` (Velodyne) or `t`
  (Ouster) for each point, and an IMU topic **with orientation** (a 9-axis IMU). The IMU inside an Ouster has none.
- **ROS 1** `.bag` files only from an Ouster with a MicroStrain IMU, through **Import ROS 1 .bag**.

For other recordings, or a 6-axis IMU, use [lio-sam-win](https://github.com/band72/lio-sam-win), which needs no WSL.

## Accuracy

LIO-SAM-V2 does not give exactly the same map twice, because its programs run at the same time and exchange messages.
Compare the map with control before using it for survey work.

## Problems

| | |
|---|---|
| No window appears | WSLg must be on: remove `guiApplications=false` from `%UserProfile%\.wslconfig`, then `wsl --update` and `wsl --shutdown` |
| RViz is black or crashes | Run `wsl -d LIO-SAM-Studio`, then `LIBGL_ALWAYS_SOFTWARE=1 lio-sam-studio` to draw without the graphics card |
| Out of memory | WSL uses half of the PC's memory. Set `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then `wsl --shutdown` |
| Reading from `C:` or `D:` is slow | Copy the recording to `\\wsl.localhost\LIO-SAM-Studio\home\lio`. Files there are deleted when LIO-SAM Studio is updated or uninstalled |
| Anything else | `~/.local/state/lio-sam-studio/studio.log` inside the distro, or `log.txt` beside a map made with `lio-sam-slam` |
