# patches/

Changes to LIO-SAM-V2, applied in name order by `image/build.sh` to a copy of the commit pinned in `upstream/`.
`upstream/` itself is never changed. Each can be offered to LIO-SAM-V2 as it stands; delete it here once upstream has it.

| Patch | What it does |
|---|---|
| `0001-Honour-the-sensor-setting...` | Reads `sensor:` from the settings file (it was ignored and always Ouster) and makes the queues between the programs deep and reliable, so scans and IMU samples are not lost. Based on lio-sam-offline's `tests/baseline/lio-sam-v2.patch` |
| `0002-Studio-portable-folders...` | LIO-SAM Studio without hard-coded folders and without live recording; a playback speed setting; `rviz:=false` for runs without a display |
| `0003-Studio-Advanced-tab...` | Tabs in LIO-SAM Studio, and the [params plugin](../plugins/params/README.md) as the second one |

To change one: clone LIO-SAM-V2 at the pinned commit with `core.autocrlf=false`, `git am` the patches, edit and commit, then
`git format-patch --zero-commit --no-signature -o PATH_TO/patches <pinned commit>`.
