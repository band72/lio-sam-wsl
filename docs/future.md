# Future expansion

Ideas, in the order they seem worth doing. Nothing here is promised. Small tasks and the release checklist are in the
[TODO](../TODO.md); the reasons behind most of these are in the [findings](findings.md).

## 1. Trust the maps

| Idea | Why | Needs |
|---|---|---|
| Find the drift with the Ouster's own IMU | the only real 6-axis recording tried gives an unusable map | a recording with that sensor **and** GPS or control points |
| Compare with surveyed control | GPS only shows about a metre | a site with control points |
| Accuracy report for each map | shows a bad map at once: scans lost, loops closed, height range, distance from GPS if there is any | - |
| Repeat the campus test before each release | the simulated recording is too easy to find small losses | about 17 minutes, and the 1.75 GB recording |

## 2. Use GPS

The SLAM code can already use GPS, but nothing gives it any. It would limit drift on long drives and put the map in real
coordinates.

1. Keep the GPS in the import and play it.
2. Turn GPS fixes into positions in metres on the topic LIO-SAM reads (`gpsTopic`).
3. Leave out bad GPS: KITTI's is wrong by tens of metres for 40 s.
4. Take away the note in the Advanced tab that the GPS settings have no effect.
5. Write LAS files in a real coordinate system.

Test on KITTI and campus, by using part of the GPS and checking against the rest.

## 3. More recordings

- Ready-made settings for KITTI and for 32 and 128 channels
- Choosing the lidar and IMU in the app when a recording has several; now only in a terminal
- Raw Velodyne packets
- Livox and other lidars without rings: needs other feature code, so a larger step
- Working out how the IMU is mounted from the recording: the gyroscope and lidar comparison used for `58_new.bag` could do it

## 4. Easier tuning

- Try several settings on a short part of a recording, and compare the results in a table
- Playback speed that slows down by itself when scans pile up; faster on fast PCs, without losses
- Presets such as indoors, outdoors on foot, and vehicle

## 5. Easier to install

- One signed installer that can also turn on WSL
- Releases to download, with checksums
- Tests on Windows 10 and other PCs, including uninstalling
- Windows on Arm

## Left out on purpose

- **Live recording from a sensor**: decided in December 2026, to keep to SLAM. It would need access to the network or USB from WSL.
- **Landmarks from `targetDetector`**: lio-sam-offline found that they distort the map.
