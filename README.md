# lio-sam-wsl

**LIO-SAM Studio for Windows, delivered through WSL2.**

A Windows installer and Start-menu app that runs the proven Ubuntu 24.04 + ROS 2 Jazzy build of
[LIO-SAM-V2](https://github.com/band72/LIO-SAM-V2) inside a dedicated WSL2 distribution. WSLg shows the
app windows and RViz on the Windows desktop, so users never see Linux.

It covers **SLAM: from a recording to a map**. Live recording from a sensor is left out.

> **Status: early.** Works on Windows 11. On LIO-SAM's campus recording the path is typically 0.3 m from GPS, on a 4.2 km KITTI
> drive 2.6 m; on another recording the map was clearly wrong
> ([findings](docs/findings.md#accuracy)). See [TODO.md](TODO.md). Without ROS or WSL, and for more kinds of recordings, there is
> [lio-sam-win](https://github.com/band72/lio-sam-win).

## Documentation

| Page | |
|---|---|
| [User guide](docs/README.md) | install, make a map, tune it, problems |
| [Findings](docs/findings.md) | accuracy measured on real recordings, and what was learned |
| [Future expansion](docs/future.md) | what could come next, and why |
| [Building the image](image/README.md), [patches](patches/README.md) | for developers |
| [TODO](TODO.md) | tasks and target versions |

## How it works

```
installer/install.ps1        per user, no administrator rights
  └─ imports the "LIO-SAM-Studio" WSL distro (Ubuntu 24.04 + ROS 2 Jazzy + LIO-SAM-V2)
  └─ Start-menu shortcut  →  launch.ps1: checks WSL, then opens the app
                                 └─ Studio + RViz on the Windows desktop through WSLg
                                 └─ settings and maps in Documents\LIO-SAM
```

## Requirements (end users)

- **Windows 11 25H2 or 26H2** x64 (Windows 10 22H2 best effort while its ESU lasts, to 2027-10-12), with hardware virtualization enabled
- **WSL 2.4.8 or later** with WSLg (`wsl --version`; update with `wsl --update`)
- 16 GB RAM recommended (SLAM + RViz on large bags use 6–10 GB)
- ~10 GB disk for the distro, plus space for bags and maps

Full version matrix: see [TODO.md](TODO.md#target-platforms-and-versions-reviewed-2026-11).

## Repository layout

| Path | Purpose |
|---|---|
| `upstream/` | Git submodule → `LIO-SAM-V2` (`ros2` branch). The application source; **not modified here**. |
| `patches/` | The changes LIO-SAM-V2 needs here, applied to a copy of `upstream/` at build time |
| `plugins/` | Additions to the app: [params](plugins/params/README.md), the Advanced tab for tuning SLAM; [recordings](plugins/recordings/README.md), the window that finds and opens recordings |
| `image/` | Builds the WSL distro (`.wsl` package) from Ubuntu 24.04 + ROS 2 Jazzy + `upstream/` |
| `launcher/` | Windows-side launcher (shortcut target, checks, the `lio-sam-slam` command) |
| `installer/` | `install.ps1`: install, update and uninstall |
| `tests/` | A simulated recording mapped inside the image, and tests of the Windows scripts |
| `docs/` | User guide, findings, future expansion |

## Getting the source

```bash
git clone --recurse-submodules https://github.com/band72/lio-sam-wsl.git
# update to the latest LIO-SAM-V2:
git submodule update --remote upstream
```

## Build it

On Linux, or in an Ubuntu WSL distro (details in [image/](image/README.md)):

```bash
sudo apt install curl patch pigz
sudo image/build.sh --version dev
```

Then on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\installer\install.ps1
```

## Known limitations

- LIO-SAM-V2 does not give exactly the same map twice
- Reading large bags from `C:\` / `D:\` through WSL is much slower than from the distro's own disk
- RViz runs through WSLg's GPU translation layer; expect lower frame rates than native Linux
- Some corporate IT policies block virtualization, which rules this route out on those machines

## License and attribution

Based on **LIO-SAM** by Tixiao Shan et al. (IROS 2020), which is licensed under **BSD 3-Clause**
(© 2020 Tixiao Shan, © 2021 Christoph Gruber), and on LeGO-LOAM (BSD 3-Clause, © 2018 Robust Field Autonomy
Lab). Code derived from either stays under BSD 3-Clause; see [licenses/](licenses/). New code written for this
project is MIT (see [LICENSE](LICENSE)). Full details, the paper citations and BibTeX are in
[NOTICE.md](NOTICE.md).

If you use this project, please cite: T. Shan et al., "LIO-SAM: Tightly-coupled Lidar Inertial Odometry via
Smoothing and Mapping," IROS 2020, pp. 5135–5142,
[doi:10.1109/IROS45743.2020.9341176](https://doi.org/10.1109/IROS45743.2020.9341176).
