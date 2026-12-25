# image/

Builds the LIO-SAM Studio WSL distro: Ubuntu 24.04, ROS 2 Jazzy and LIO-SAM-V2 with [../patches/](../patches/README.md).

```bash
sudo apt install curl patch pigz
sudo image/build.sh --version v2026.12.0      # writes dist/lio-sam-studio-v2026.12.0.wsl and its .sha256
```

Works on any x86_64 Linux as root, WSL included. Downloads about 1.5 GB the first time. Everything happens in two
folders under `/var/tmp/lio-sam-image` (`--work`); nothing is installed on the machine itself. If Ubuntu's package server
is slow or unreachable, add `--mirror http://us.archive.ubuntu.com/ubuntu/`.

| File | |
|---|---|
| `versions.env` | the Ubuntu base and ROS 2 package source, with checksums |
| `build-packages.txt` | what compiling needs; not shipped |
| `runtime-packages.txt` | what ships. Libraries the programs link to are found and added by `build.sh` |
| `python-wheels.txt` | Python packages Ubuntu does not have, with checksums |
| `scripts/` | programs added to LIO-SAM-V2's `scripts/`: playback without losses, SLAM without the app, ROS 1 import, the Advanced section, PLY export |
| `rootfs/` | files copied into the image: WSL settings and the `lio-sam-*` commands |

Ubuntu and ROS 2 packages are the newest at build time; the image lists them in `/opt/lio-sam/packages.txt`.

Test in the image, as its user (about two minutes): `bash tests/smoke.sh`. It maps two simulated recordings with a known path, the second
a ROS 1 recording whose IMU has no orientation, and fails if the result is more than 15 cm off.
