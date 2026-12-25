# LIO-SAM Studio in WSL: SLAM only

**Goal.** A Windows user installs LIO-SAM Studio, opens it from the Start menu, picks a recording and gets a map.
They never see Linux.

**Decided by the project owner:** it uses ROS 2 (LIO-SAM-V2). Live recording is left out; only the SLAM part ships.

## Approaches

| | Gain | Cost |
|---|---|---|
| lio-sam-offline in WSL | Small, repeatable maps | Not ROS 2; already on Windows natively as lio-sam-win |
| **LIO-SAM-V2 on ROS 2, SLAM only (chosen)** | The ROS 2 pipeline, RViz | Needs patches; results vary between runs |
| LIO-SAM-V2 with live recording | Everything | Sensor networking through WSL; needs a real sensor to test |

## Design

- **Source:** `upstream/` stays LIO-SAM-V2, pinned and unchanged. `patches/` is applied to a copy at build time, as in
  lio-sam-win, and written so that it can be offered upstream.
- **Image:** `image/build.sh` makes two Ubuntu 24.04 systems: one to compile in, one that ships. The second gets only the
  libraries the compiled programs link to. Output: a `.wsl` file and its SHA-256.
- **Accuracy:** scans must not be lost. Queues are deep and reliable, playback defaults to 0.4x, and `tests/smoke.sh` maps a
  simulated recording and compares the path with the truth.
- **Windows side:** PowerShell 5.1 scripts, per user, no administrator rights. Imports the distro as `LIO-SAM-Studio`.
- **Data:** settings and maps are in `Documents\LIO-SAM`, outside the distro, so updating replaces the distro safely.
- **Out of scope:** live recording, landmarks from the target detector, a signed `.exe` installer (later).
