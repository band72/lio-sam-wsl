# params: tune LIO-SAM

The **Advanced** tab of LIO-SAM Studio: LIO-SAM's settings as a form, with what each does, its unit and the values that can work.
It edits the settings file chosen under **Configuration**, so `lio-sam-slam --config` uses the same values.

| File | |
|---|---|
| `settings.py` | the settings, their limits, the presets, and which settings are left out and why |
| `params_file.py` | reads and changes a settings file; comments and all other lines stay as they are |
| `tab.py` | the form |

The settings are those in [lio-sam-ros2's `config/`](https://github.com/band72/lio-sam-ros2/tree/ros2/config). Its five files are the
same as the ones in `upstream/config`, which the image installs, so there is no second copy here. The presets come from three of them:

| Preset | File |
|---|---|
| Survey grade | `params_survey_grade.yaml` |
| Medium accuracy, slow | `params_med_accuracy_slow.yaml` |
| Medium accuracy, fast | `params_med_accuracy_fast.yaml` |

A preset leaves the lidar and IMU settings alone. **As installed** puts back everything in the chosen file.

ROS 2 refuses `1000` where it expects `1000.0`, and LIO-SAM then stops. The form always writes numbers the right way, and corrects
those written by hand when you save.

`patches/0003` adds the tab to the app. Test with `python3 tests/test_params.py` (needs `python3-tk` and `python3-yaml`).
To add a setting, add a line to `settings.py`.
