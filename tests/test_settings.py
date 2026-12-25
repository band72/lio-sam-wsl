#!/usr/bin/env python3
"""Tests how the Advanced section reads, checks and writes settings files.   usage: test_settings.py SCRIPTS_FOLDER CONFIG_FOLDER"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, sys.argv[1])
from advanced_settings import FIELDS, check, parse, read, replace, show  # noqa: E402


def raw(text):
    return yaml.safe_load(text)["/**"]["ros__parameters"]


def refused(name, text):
    try:
        parse(name, text)
    except ValueError as e:
        return str(e)
    raise AssertionError(f"{name}: {text!r} was accepted")


files = sorted(Path(sys.argv[2]).glob("params*.yaml"))
assert files
for path in files:
    text = path.read_text(encoding="utf-8")
    values, wrong = read(text)
    assert not wrong, (path.name, wrong)
    assert values.keys() == FIELDS.keys(), (path.name, FIELDS.keys() ^ values.keys())
    check(values)
    # what a field shows is read back as the same value, and writing the same values changes no setting
    assert {n: parse(n, v if isinstance(v, bool) else show(v)) for n, v in values.items()} == values, path.name
    assert raw(replace(text, values)) == raw(text), path.name

    # every setting changed at once: right value and type, and nothing else touched
    new = {}
    for name, value in values.items():
        new[name] = not value if isinstance(value, bool) else value + 1 if isinstance(value, (int, float)) else \
            [v + 1 for v in value] if isinstance(value, list) else "ouster" if value == "velodyne" else "velodyne" if name == "sensor" else value + "2"
    after = raw(replace(text, new))
    for name, value in raw(text).items():
        assert after[name] == new.get(name, value) and type(after[name]) is type(value), (path.name, name, after[name])
    count = lambda t: t.count("#")  # noqa: E731
    assert count(replace(text, new)) == count(text), path.name

text = '/**:\n  ros__parameters:\n    # N_SCAN: 8\n    N_SCAN: 16   # rings\n    edgeThreshold: 1\n    imuAccNoise: 1e-3\n    other: 5\n'
values, wrong = read(text)
assert values == {"N_SCAN": 16, "edgeThreshold": 1.0, "imuAccNoise": 0.001} and wrong == {"edgeThreshold", "imuAccNoise"}
assert replace(text, {"N_SCAN": 32, "edgeThreshold": 1.0, "imuAccNoise": 0.00001, "imuHasOrientation": False}) == \
    '/**:\n  ros__parameters:\n    # N_SCAN: 8\n    N_SCAN: 32   # rings\n    edgeThreshold: 1.0\n    imuAccNoise: 0.00001\n    other: 5\n    imuHasOrientation: false\n'

for name, wrong in (("N_SCAN", "16.5"), ("N_SCAN", "0"), ("N_SCAN", ""), ("edgeThreshold", "abc"), ("edgeThreshold", "nan"), ("edgeThreshold", "1 2"),
                    ("lidarMinRange", "-1"), ("imuRPYWeight", "1.1"), ("sensor", "livox"), ("imuTopic", 'a"b'), ("extrinsicTrans", "1, 2"),
                    ("extrinsicRot", "1 0 0 0 1 0 0 0 -1"), ("extrinsicRot", "2 0 0 0 1 0 0 0 2")):
    refused(name, wrong)
assert parse("extrinsicRot", "-1, 0, 0, 0, -1, 0, 0, 0, 1") == [-1, 0, 0, 0, -1, 0, 0, 0, 1]
try:
    check({"lidarMinRange": 5.0, "lidarMaxRange": 5.0})
    raise AssertionError("nearest = farthest was accepted")
except ValueError:
    pass
print(f"settings: all passed ({len(files)} files, {len(FIELDS)} settings)")
