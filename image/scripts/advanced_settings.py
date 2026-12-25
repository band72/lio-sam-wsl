"""The Advanced section of the survey window: LIO-SAM's settings as fields, for tuning a map.

The settings file stays the source: only the values that were changed are replaced in its text, so comments and settings
that are not shown here are kept.
"""
import math
import os
import re
import tkinter as tk
from decimal import Decimal
from tkinter import messagebox, simpledialog, ttk

import yaml

ANY, NOT_NEGATIVE, POSITIVE = "a number", "0 or more", "above 0"
# Left out because they change nothing here: GPS (only the lidar and the IMU are played), surroundingKeyframeSize (LIO-SAM
# no longer uses it), names of frames, and savePCD, which deletes a folder.
# tab: [(name in the file, type, label, allowed values, explanation)]. Types: bool, int, float, str, or the number of floats in a list.
SETTINGS = {
    "Lidar": [
        ("sensor", str, "Lidar type", ("velodyne", "ouster"), "Velodyne points have 'time', Ouster points have 't'"),
        ("N_SCAN", int, "Channels", POSITIVE, "Laser rings: 16, 32, 64 or 128"),
        ("Horizon_SCAN", int, "Points per ring", POSITIVE, "Velodyne 1800; Ouster 512, 1024 or 2048"),
        ("downsampleRate", int, "Use every n-th ring", POSITIVE, "1 uses all; 2 is faster with 64 rings or more"),
        ("lidarMinRange", float, "Nearest point (m)", NOT_NEGATIVE, "Raise it to leave out the vehicle or the person carrying it"),
        ("lidarMaxRange", float, "Farthest point (m)", POSITIVE, "Lower it if far points are noisy"),
        ("pointCloudTopic", str, "Lidar topic", None, "Imported recordings: /points_raw"),
        ("imuTopic", str, "IMU topic", None, "Imported recordings: /imu_correct"),
    ],
    "IMU": [
        ("imuHasOrientation", bool, "IMU gives orientation", None, "Off for a 6-axis IMU, such as the one inside an Ouster"),
        ("useImuHeadingInitialization", bool, "Start with the IMU's heading", None, "Off: the map starts facing along x"),
        ("imuAccNoise", float, "Accelerometer noise", POSITIVE, "Higher trusts the accelerometer less"),
        ("imuGyrNoise", float, "Gyroscope noise", POSITIVE, "Higher trusts the gyroscope less"),
        ("imuAccBiasN", float, "Accelerometer bias drift", POSITIVE, "Higher lets its bias change faster"),
        ("imuGyrBiasN", float, "Gyroscope bias drift", POSITIVE, "Higher lets its bias change faster"),
        ("imuGravity", float, "Gravity (m/s²)", POSITIVE, "What the IMU measures at rest"),
        ("imuRPYWeight", float, "Weight of IMU roll and pitch", (0.0, 1.0), "0 uses the lidar only, 1 the IMU only"),
    ],
    "IMU mounting": [
        ("extrinsicTrans", 3, "Lidar to IMU offset (m)", ANY, "x, y, z"),
        ("extrinsicRot", 9, "Rotation of acceleration and gyro", "rotation", "IMU to lidar, 3 x 3, row by row"),
        ("extrinsicRPY", 9, "Rotation of orientation", "rotation", "3 x 3, row by row"),
    ],
    "Features": [
        ("edgeThreshold", float, "Edge threshold", POSITIVE, "Points rougher than this are edges; lower finds more"),
        ("surfThreshold", float, "Surface threshold", POSITIVE, "Has almost no effect: every point that is not an edge is used"),
        ("edgeFeatureMinValidNum", int, "Fewest edges in a scan", NOT_NEGATIVE, "Scans with fewer are not matched"),
        ("surfFeatureMinValidNum", int, "Fewest surface points in a scan", NOT_NEGATIVE, "Scans with fewer are not matched"),
        ("odometrySurfLeafSize", float, "Surface spacing in a scan (m)", POSITIVE, "0.4 outdoors, 0.2 indoors; smaller is slower"),
        ("mappingCornerLeafSize", float, "Edge spacing in the map (m)", POSITIVE, "0.2 outdoors, 0.1 indoors; smaller is slower"),
        ("mappingSurfLeafSize", float, "Surface spacing in the map (m)", POSITIVE, "0.4 outdoors, 0.2 indoors; smaller is slower"),
    ],
    "Mapping": [
        ("surroundingkeyframeAddingDistThreshold", float, "New keyframe after (m)", NOT_NEGATIVE, "Smaller gives a denser, larger map"),
        ("surroundingkeyframeAddingAngleThreshold", float, "New keyframe after turning (rad)", NOT_NEGATIVE, "0.2 rad is 11 degrees"),
        ("surroundingKeyframeDensity", float, "Spacing of keyframes to match (m)", POSITIVE, "Smaller matches with more keyframes and is slower"),
        ("surroundingKeyframeSearchRadius", float, "Match with keyframes within (m)", POSITIVE, "Larger is steadier outdoors, and slower"),
        ("z_tollerance", float, "Height limit (m)", POSITIVE, "Keeps height within this of 0; 1000 is no limit"),
        ("rotation_tollerance", float, "Roll and pitch limit (rad)", POSITIVE, "For a flat floor; 1000 is no limit"),
        ("mappingProcessInterval", float, "Shortest time between scans (s)", NOT_NEGATIVE, "0 uses every scan"),
        ("numberOfCores", int, "Processor cores", POSITIVE, "For matching scans"),
    ],
    "Loop closure": [
        ("loopClosureEnableFlag", bool, "Close loops", None, "Corrects drift where the path returns to a place"),
        ("loopClosureFrequency", float, "Searches per second", POSITIVE, "Of playback on this PC, not of the recording"),
        ("historyKeyframeSearchRadius", float, "Search within (m)", POSITIVE, "Raise it if drift is larger than this"),
        ("historyKeyframeSearchTimeDiff", float, "Only places older than (s)", NOT_NEGATIVE, "Avoids loops with where it just was"),
        ("historyKeyframeSearchNum", int, "Keyframes on each side", NOT_NEGATIVE, "Joined to compare the old place"),
        ("historyKeyframeFitnessScore", float, "Worst match to accept", POSITIVE, "Smaller is stricter; wrong loops bend the map"),
    ],
    "Live view": [
        ("globalMapVisualizationSearchRadius", float, "Show the map within (m)", POSITIVE, "RViz only; the saved map is not affected"),
        ("globalMapVisualizationPoseDensity", float, "Spacing of keyframes shown (m)", POSITIVE, "RViz only"),
        ("globalMapVisualizationLeafSize", float, "Spacing of points shown (m)", POSITIVE, "RViz only; larger is faster"),
    ],
}
FIELDS = {name: (type_, label, allowed) for rows in SETTINGS.values() for name, type_, label, allowed, _ in rows}


def number(value):
    """A decimal number as ROS needs it: always with a point, or it is taken for a whole number and refused."""
    text = format(Decimal(repr(float(value))), "f")
    return text if "." in text else text + ".0"


def show(value):
    return ", ".join(number(v) for v in value) if isinstance(value, list) else number(value) if isinstance(value, float) else str(value)


def parse(name, text):
    """The value of what was typed. Raises ValueError with a message for the user."""
    type_, label, allowed = FIELDS[name]
    if type_ is bool:
        return bool(text)
    text = str(text).strip()
    if type_ is str:
        if isinstance(allowed, tuple) and text not in allowed:
            raise ValueError(f"{label}: choose {' or '.join(allowed)}.")
        if not re.fullmatch(r"[A-Za-z0-9_/~]+", text):
            raise ValueError(f"{label}: use letters, digits, _ and / only.")
        return text
    count = type_ if isinstance(type_, int) else 1
    try:
        values = [int(text)] if type_ is int else [float(v) for v in re.split(r"[\s,]+", text.strip("[] "))]
    except ValueError:
        raise ValueError(f"{label}: must be {'a whole number' if type_ is int else 'a number' if count == 1 else f'{count} numbers'}.") from None
    if len(values) != count or not all(map(math.isfinite, values)):
        raise ValueError(f"{label}: must be {'a number' if count == 1 else f'{count} numbers'}.")
    if type_ is int and abs(values[0]) > 2**31 - 1:
        raise ValueError(f"{label}: is too large.")
    if (allowed == POSITIVE and values[0] <= 0) or (allowed == NOT_NEGATIVE and values[0] < 0):
        raise ValueError(f"{label}: must be {allowed}.")
    if isinstance(allowed, tuple) and not allowed[0] <= values[0] <= allowed[1]:
        raise ValueError(f"{label}: must be from {allowed[0]:g} to {allowed[1]:g}.")
    if allowed == "rotation":
        a, b, c = values[:3], values[3:6], values[6:]
        cross = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
        lengths = [sum(v * v for v in row) for row in (a, b)]
        if max(abs(x - y) for x, y in zip(cross + lengths, c + [1, 1])) > 0.01:
            raise ValueError(f"{label}: is not a rotation. Rows must have length 1 and be at right angles, without mirroring.")
    return values if count > 1 else values[0]


def read(text):
    """The settings in the text of a file that have a field here, and the names of those ROS would refuse, such as 1 for 1.0."""
    try:
        found = yaml.safe_load(text)["/**"]["ros__parameters"]
        values, wrong = {}, set()
        for name, value in found.items():
            if name in FIELDS and value is not None:
                type_ = FIELDS[name][0]
                if type_ is bool and not isinstance(value, bool):
                    raise ValueError(f"{name} must be true or false")
                values[name] = [float(v) for v in value] if isinstance(type_, int) else type_(value)
                if not all(isinstance(v, float) for v in value) if isinstance(type_, int) else not isinstance(value, type_):
                    wrong.add(name)
        return values, wrong
    except (yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError) as e:
        raise ValueError(f"The settings file cannot be read: {e}") from None


def replace(text, values):
    """The text of a settings file with new values; everything else stays as it is."""
    for name, value in values.items():
        new = {bool: str(value).lower(), str: f'"{value}"' if name != "sensor" else value}.get(type(value)) or \
            (f"[{show(value)}]" if isinstance(value, list) else show(value))
        # a list in brackets, over any number of lines, or the rest of the line up to a comment
        text, count = re.subn(rf"^([ \t]+{name}[ \t]*:[ \t]*)(?:\[[^\]]*\]|(?:\"[^\"\n]*\"|[^#\n\"]*[^#\s\"]))",
                              lambda m, new=new: m[1] + new, text, count=1, flags=re.M)
        if not count:
            indent = re.search(r"ros__parameters:.*\n(?:[ \t]*(?:#.*)?\n)*([ \t]+)", text)[1]
            text = text.rstrip("\n") + f"\n{indent}{name}: {new}\n"
    return text


def check(values):
    if values["lidarMinRange"] >= values["lidarMaxRange"]:
        raise ValueError("Nearest point must be less than Farthest point.")


class AdvancedSettings(tk.Frame):
    """on_saved(name) is called after a settings file was written."""

    def __init__(self, parent, config_dir, default_dir, on_saved):
        super().__init__(parent)
        self.config_dir, self.default_dir, self.on_saved = config_dir, default_dir, on_saved
        self.name, self.text, self.saved, self.defaults, self.vars, self.default_labels = None, "", {}, {}, {}, {}
        self.rewrite = set()  # settings the file lacks or has in a form ROS refuses
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill=tk.X)
        for tab, rows in SETTINGS.items():
            page = tk.Frame(self.tabs, padx=8, pady=4)
            self.tabs.add(page, text=tab)
            page.columnconfigure(3, weight=1)
            for row, (name, type_, label, allowed, help_) in enumerate(rows):
                tk.Label(page, text=label).grid(row=row, column=0, sticky="w")
                var = tk.BooleanVar(self) if type_ is bool else tk.StringVar(self)
                if type_ is bool:
                    field = tk.Checkbutton(page, variable=var)
                elif type_ is str and allowed:
                    field = ttk.Combobox(page, textvariable=var, values=allowed, state="readonly", width=12)
                else:
                    field = tk.Entry(page, textvariable=var, width={int: 14, float: 14, str: 24}.get(type_, 14 + 5 * type_ if isinstance(type_, int) else 14))
                field.grid(row=row, column=1, sticky="w", padx=6, pady=1)
                self.default_labels[name] = tk.Label(page, fg="gray40")
                self.default_labels[name].grid(row=row, column=2, sticky="w", padx=4)
                tk.Label(page, text=help_, fg="gray40").grid(row=row, column=3, sticky="w")
                self.vars[name] = var
                var.trace_add("write", lambda *_: self._show_state())
        bar = tk.Frame(self)
        bar.pack(fill=tk.X, pady=4)
        tk.Button(bar, text="Save", command=self.save).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="Save as…", command=self.save_as).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="Undo changes", command=lambda: self._fill(self.saved)).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="Defaults", command=lambda: self._fill(self.defaults)).pack(side=tk.LEFT, padx=2)
        self.state = tk.Label(bar)
        self.state.pack(side=tk.LEFT, padx=8)

    def load(self, name):
        """Shows a settings file. Raises OSError or ValueError, and then keeps showing the one before."""
        with open(os.path.join(self.config_dir, name), encoding="utf-8") as f:
            text = f.read()
        values, wrong = read(text)
        shipped = os.path.join(self.default_dir, name)
        # Someone's own file has no shipped version; params.yaml's values are then the defaults.
        defaults = {}
        for path in (os.path.join(self.default_dir, "params.yaml"), shipped):
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    defaults.update(read(f.read())[0])
        self.name, self.text, self.defaults = name, text, defaults
        self.saved = {**defaults, **values}
        self.rewrite = wrong | (self.saved.keys() - values.keys())
        for field, label in self.default_labels.items():
            default = defaults.get(field)
            label.config(text="" if isinstance(default, list) or default is None else
                         f"default {('off', 'on')[default] if isinstance(default, bool) else show(default)}")
        self._fill(self.saved)

    def _fill(self, values):
        for name, var in self.vars.items():
            value = values.get(name, "")
            var.set(value if isinstance(value, bool) else show(value))
        self._show_state()

    def _changes(self):
        """What differs from the file. Raises ValueError if a field is wrong."""
        values = {name: parse(name, var.get()) for name, var in self.vars.items()}
        check(values)
        return {name: value for name, value in values.items() if value != self.saved.get(name)}

    def changed(self):
        try:
            return bool(self._changes())
        except ValueError:
            return True

    def _show_state(self):
        try:
            count = len(self._changes())
            self.state.config(text=f"{count} changed, not saved. Start SLAM uses them." if count else "", fg="#b35c00")
        except ValueError as e:
            self.state.config(text=str(e), fg="#c62828")

    def current_text(self):
        """The settings as shown, as the text of a settings file. Raises ValueError if a field is wrong."""
        return replace(self.text, {**{name: self.saved[name] for name in self.rewrite}, **self._changes()})

    def save(self, name=None):
        name = name or self.name
        try:
            text = self.current_text()
            path = os.path.join(self.config_dir, name)
            with open(path + ".new", "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(path + ".new", path)
            self.load(name)
        except (OSError, ValueError) as e:
            messagebox.showerror("Not saved", str(e), parent=self)
            return False
        self.on_saved(name)
        return True

    def save_as(self):
        name = simpledialog.askstring("Save as", "Name for these settings:", parent=self)
        if not name:
            return
        name = re.sub(r"^params_?|\.yaml$", "", name.strip())
        if not re.fullmatch(r"[\w -]+", name):
            messagebox.showerror("Not saved", "Use letters, digits, spaces, - and _ only.", parent=self)
            return
        name = f"params_{name}.yaml"
        if os.path.exists(os.path.join(self.config_dir, name)) and \
                not messagebox.askyesno("Save as", f"{name} exists. Replace it?", parent=self):
            return
        self.save(name)
