# TODO: lio-sam-wsl

LIO-SAM-V2 on ROS 2 in WSL, **SLAM only** (decided 2026-12): recording to map, no live recording
([design](docs/superpowers/specs/2026-12-24-wsl-slam-design.md)).

## Target platforms and versions (reviewed 2026-11)

| Component | Target | Notes |
|---|---|---|
| Windows (primary) | **Windows 11 25H2 and 26H2**, x64 | 24H2 Home/Pro left servicing on 2026-10-13; 25H2 Home/Pro is serviced to 2027-10-12 |
| Windows (best effort) | Windows 10 22H2 x64 **with ESU** | Free consumer ESU runs to 2027-10-12; drop support after that |
| WSL | **WSL 2.4.8 or later** (`wsl --version`), WSLg enabled | Store-delivered WSL; required for `.wsl` packages and current WSLg |
| Distro base | **Ubuntu 24.04 LTS** | Required by ROS 2 Jazzy |
| ROS 2 | **Jazzy Jalisco (LTS, EOL May 2029)** | Same version as LIO-SAM-V2 |
| Architecture | x64 only for v1 | Windows on Arm: evaluate after v1 |

## Phase 0: Project setup
- [ ] Pin `upstream/` to a tagged LIO-SAM-V2 release per version; version this repo as `vYYYY.MM.N`
- [ ] Add issue templates asking for `winver`, `wsl --version` and `wsl -l -v` output
- [ ] Turn on branch protection for `main` and require CI to pass

## Phase 1: Portability patches (`patches/`)
- [x] Remove hard-coded paths in `lio_sam_gui.py`; folders can be set with environment variables
- [x] Honour `sensor:` and stop losing scans and IMU samples between the programs
- [x] Playback speed setting; `rviz:=false`
- [ ] Offer the patches to LIO-SAM-V2, then delete them here
- `run_survey.sh` and `record_survey.sh` keep their hard-coded paths: they are not shipped (`lio-sam-slam` replaces the first)

## Phase 2: WSL distro image (`image/`)
- [x] `build.sh`: Ubuntu 24.04, ROS 2 Jazzy, GTSAM 4.2; compiled in one system, shipped in another without build tools
- [x] App in `/opt/lio-sam/`, non-root default user, `/etc/wsl.conf` and `/etc/wsl-distribution.conf`
- [x] `.wsl` package with SHA-256
- [x] `lio-sam-slam`: a map without the app
- [x] Smoke test: maps a simulated recording and checks the path
- [x] Accept IMUs without orientation (such as the Ouster's own), as lio-sam-offline does
- [x] Import ROS 1 bags from any lidar with `ring` and a time for each point
- [x] Advanced section: the SLAM settings as fields, for tuning
- [ ] Import raw Velodyne packets

## Phase 3: Launcher (`launcher/`)
- [x] Start-menu shortcut without a console window, app icon
- [x] Checks with clear messages: Windows build, WSL version, WSLg
- [x] `lio-sam-slam` from a Windows terminal, with Windows paths
- [x] Memory advice and copying recordings into the distro: in the [guide](docs/README.md#problems)

## Phase 4: Installer (`installer/`)
- [x] `install.ps1`: per user, no administrator rights; Settings > Apps entry; maps in `Documents\LIO-SAM`
- [x] Update replaces the distro and keeps maps and settings
- [ ] Installer for download (Inno Setup or WiX) that can also turn on WSL
- [ ] Code signing with **Azure Artifact Signing** (~$9.99/month) or an OV certificate; EV certificates no longer give instant SmartScreen trust, so plan for reputation to build over the first downloads

## Out of scope
- Live recording from a sensor
- Landmarks from `targetDetector`: lio-sam-offline found that it distorts the map

## Phase 6: CI, testing and release
- [x] GitHub Actions (`ci.yml`): image and smoke test on `ubuntu-24.04`, Windows scripts on `windows-2025`
- [ ] Test matrix on clean VMs: Windows 11 25H2, Windows 11 26H2, Windows 10 22H2 (ESU)
- [x] On one Windows 11 PC (26200, WSL 2.6.3): install, update, app with RViz, export, and the simulated recording (path error 1 cm)
- [x] Compare with GPS on a real recording: KITTI `2011_09_30_drive_0028` ([result](docs/README.md#accuracy))
- [ ] Find out why the long Ouster recording with its own IMU drifts; it has no GPS, so a similar one with control is needed
- [x] Compare with lio-sam-offline on the campus VLP-16 bag: both 0.30 m from GPS (median). Its LIO-SAM-V2 runs without our
      patches were 4-10 m off
- [ ] Performance check: conversion and SLAM time on the 27 GB sample bag, from `/mnt/*` versus inside the distro
- [ ] Release artifacts: `.wsl` package, signed installer, SHA-256 checksums, release notes
- [ ] `THIRD_PARTY_NOTICES.md` (Ubuntu, ROS 2 Apache-2.0, GTSAM BSD, PCL BSD, OpenCV Apache-2.0, Qt LGPL, Python packages)
- [x] User guide in `docs/`

Larger ideas: [future expansion](docs/future.md).

## Ongoing
- [ ] Re-test when a new Windows 11 annual release ships (each H2) and when WSL updates
- [ ] Re-base the image on the next ROS 2 LTS before Jazzy reaches end of life (May 2029)
