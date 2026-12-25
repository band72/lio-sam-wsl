"""Tests of plugins/params. The window tests need a display and are skipped without one.

usage: python3 tests/test_params.py
UPSTREAM: LIO-SAM-V2 with patches/ applied, default upstream/. In the image it tests what is installed there.
"""
import os
import re
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_recordings import make_ros2  # noqa: E402

INSTALLED = os.environ.get("LIO_SAM_ROOT")
REPO = Path(INSTALLED or Path(__file__).resolve().parent.parent)
UPSTREAM = Path(os.environ.get("UPSTREAM") or INSTALLED or REPO / "upstream")
sys.path.insert(0, str(REPO))
from plugins.params import tab as tab_module  # noqa: E402
from plugins.params.params_file import ParamsError, ParamsFile  # noqa: E402
from plugins.params.settings import NOT_SHOWN, PRESETS, SETTINGS, check_together, parse, show  # noqa: E402

CONFIG = UPSTREAM / "config"
FILES = sorted(CONFIG.glob("params*.yaml"))


def load(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))["/**"]["ros__parameters"]


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        for f in FILES:
            shutil.copy(f, self.dir)
        self.path = self.dir / "params.yaml"


class SettingsTest(unittest.TestCase):
    def test_every_setting_in_the_files_is_in_the_form_or_explained(self):
        self.assertGreaterEqual(len(FILES), 5)
        for f in FILES:
            self.assertEqual(set(load(f)) - set(SETTINGS) - set(NOT_SHOWN), set(), f.name)

    @unittest.skipIf(INSTALLED, "needs the source code")
    def test_defaults_and_types_are_those_of_lio_sam(self):
        source = UPSTREAM / "include/lio_sam/utility.hpp"
        code = dict(re.findall(r'declare_parameter\("(\w+)", ([^)]+)\)', source.read_text()))
        for name, setting in SETTINGS.items():
            text, kind = code[name], type(setting.default)
            if kind is tuple:
                continue
            self.assertEqual({"true": True, "false": False}.get(text, kind(text.strip('"'))) if kind is not int else int(text),
                             setting.default, name)
            if kind is not str:
                self.assertEqual("." in text or "e-" in text, kind is float, name)

    def test_installed_files_are_valid(self):
        for f in FILES:
            values = {n: ParamsFile(f).value(n) for n in SETTINGS}
            check_together(values)
            self.assertEqual(ParamsFile(f).refused(), [])

    def test_values_that_cannot_work(self):
        for name, text, says in (
                ("mappingSurfLeafSize", "0", "more than 0"), ("numberOfCores", "2.5", "whole"), ("N_SCAN", "0", "at least 1"),
                ("lidarMaxRange", "far", "not a number"), ("lidarMaxRange", "nan", "not a number"), ("imuGravity", "-9.8", "at least"),
                ("imuRPYWeight", "1.5", "at most 1"), ("sensor", "riegl", "velodyne or ouster"), ("imuTopic", 'a"b', "topic"),
                ("imuTopic", "", "topic"), ("extrinsicTrans", ["1", "2"], "3 numbers"),
                ("extrinsicRot", "1 0 0 0 1 0 0 0 2".split(), "not a rotation"),
                ("extrinsicRot", "1 0 0 0 1 0 0 0 -1".split(), "mirrors")):
            with self.assertRaisesRegex(ValueError, says, msg=f"{name} {text}"):
                parse(SETTINGS[name], text)
        self.assertEqual(parse(SETTINGS["extrinsicRot"], "-1 0 0 0 1 0 0 0 -1".split())[0], -1)

    def test_shown_values_read_back_the_same(self):
        for f in FILES:
            for name, setting in SETTINGS.items():
                value = ParamsFile(f).value(name)
                self.assertEqual(parse(setting, show(value)), value, name)


class ParamsFileTest(Folder):
    def test_only_the_changed_value_changes(self):
        before = self.path.read_text().splitlines()
        ParamsFile(self.path).save({"mappingSurfLeafSize": 0.35})
        after = self.path.read_text().splitlines()
        different = [(a, b) for a, b in zip(before, after) if a != b]
        self.assertEqual(len(before), len(after))
        self.assertEqual(len(different), 1)
        self.assertRegex(different[0][1], r"^    mappingSurfLeafSize: 0\.35 +# default: 0\.4 - outdoor")
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name.startswith(".")], [])

    def test_every_setting_can_be_changed(self):
        new = {}
        for name, s in SETTINGS.items():
            if type(s.default) is bool:
                new[name] = not ParamsFile(self.path).value(name)
            elif s.choices:
                new[name] = "ouster"
            elif type(s.default) is str:
                new[name] = "/other/topic"
            elif type(s.default) is tuple:
                new[name] = (0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)[:len(s.default)]
            else:
                new[name] = type(s.default)(7)
        for f in FILES:
            path = self.dir / f.name
            other = {k: v for k, v in load(path).items() if k not in SETTINGS}
            ParamsFile(path).save(new)
            saved = load(path)
            for name, value in new.items():
                got = tuple(saved[name]) if isinstance(value, tuple) else saved[name]
                self.assertEqual(got, value, name)
                self.assertIs(type(got), type(value), name)
            self.assertEqual({k: v for k, v in saved.items() if k not in SETTINGS}, other)
            self.assertEqual(path.read_text().count("#"), f.read_text().count("#"))

    def test_numbers_keep_the_point_ros_needs(self):
        for value in (1000.0, 1e-5, 1e20, 0.1, -3.0):
            ParamsFile(self.path).save({"lidarMaxRange": value})
            got = load(self.path)["lidarMaxRange"]
            self.assertIsInstance(got, float)
            self.assertEqual(got, value)
            self.assertIn(".", ParamsFile(self.path).texts("lidarMaxRange"))

    def test_finds_numbers_that_ros_refuses(self):
        text = self.path.read_text().replace("lidarMaxRange: 1000.0", "lidarMaxRange: 80").replace("N_SCAN: 16", "N_SCAN: 16.0")
        self.path.write_text(text.replace("extrinsicTrans:  [ 0.0,", "extrinsicTrans:  [ 0,"))
        f = ParamsFile(self.path)
        self.assertEqual(sorted(f.refused()), ["N_SCAN", "extrinsicTrans", "lidarMaxRange"])
        f.save({n: f.value(n) for n in f.refused()})
        self.assertEqual(ParamsFile(self.path).refused(), [])
        self.assertEqual(ParamsFile(self.path).value("lidarMaxRange"), 80)

    def test_settings_missing_from_the_file_are_added(self):
        for end in ("", "\n"):
            path = self.dir / "params_survey_grade.yaml"
            path.write_text((CONFIG / path.name).read_text().rstrip("\n") + end)
            self.assertEqual(ParamsFile(path).value("gpsSampleDistance"), 5.0)
            ParamsFile(path).save({"gpsSampleDistance": 8.0, "landmarkVariance": 0.5})
            self.assertEqual((load(path)["gpsSampleDistance"], load(path)["landmarkVariance"]), (8.0, 0.5))

    def test_windows_line_endings_and_byte_order_mark(self):
        self.path.write_bytes(b"\xef\xbb\xbf" + self.path.read_bytes().replace(b"\n", b"\r\n"))
        lines = self.path.read_bytes().count(b"\r\n")
        ParamsFile(self.path).save({"extrinsicRot": (0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0), "z_tollerance": 2.0})
        data = self.path.read_bytes()
        self.assertEqual((data.count(b"\r\n"), data.count(b"\n")), (lines, lines))
        self.assertEqual(load(self.path)["extrinsicRot"][1], -1.0)

    def test_empty_value(self):
        self.path.write_text(self.path.read_text().replace("N_SCAN: 16 ", "N_SCAN: "))
        with self.assertRaises(ValueError):
            ParamsFile(self.path).value("N_SCAN")
        ParamsFile(self.path).save({"N_SCAN": 32})
        self.assertEqual(load(self.path)["N_SCAN"], 32)

    def test_files_that_are_not_settings(self):
        for text in ("", "a: 1", "/**:\n  ros__parameters:\n", "a: [", "/**:\n  ros__parameters:\n    N_SCAN: 1\n    N_SCAN: 2\n"):
            self.path.write_text(text)
            with self.assertRaises(ParamsError):
                ParamsFile(self.path)
        with self.assertRaises(ParamsError):
            ParamsFile(self.dir / "none.yaml")


def display():
    try:
        tk.Tk().destroy()
        return True
    except tk.TclError:
        return False


@unittest.skipUnless(display(), "no display")
class TabTest(Folder):
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.config = tk.StringVar(self.root, "params.yaml")
        self.added = []
        self.tab = tab_module.AdvancedTab(self.root, self.config, str(self.dir), str(CONFIG), self.added.append)
        self.tab.pack()
        self.box = mock.patch.object(tab_module, "messagebox").start()
        self.addCleanup(mock.patch.stopall)

    def set(self, name, text):
        self.tab.vars[name].set(text)

    def state(self, button):
        return str(button["state"])

    def test_change_and_save(self):
        self.assertEqual(self.state(self.tab.btn_save), "disabled")
        self.set("mappingSurfLeafSize", "0.35")
        self.assertEqual(self.tab.edited(), ["mappingSurfLeafSize"])
        self.assertIn("Not saved", self.tab.status["text"])
        self.assertEqual(load(self.path)["mappingSurfLeafSize"], 0.2)
        self.tab.btn_save.invoke()
        self.assertEqual(load(self.path)["mappingSurfLeafSize"], 0.35)
        self.assertEqual(self.tab.edited(), [])

    def test_wrong_value_cannot_be_saved(self):
        self.set("lidarMaxRange", "0.5")
        self.assertIn("less than lidarMaxRange", self.tab.status["text"])
        self.assertEqual(self.state(self.tab.btn_save), "disabled")
        self.assertFalse(self.tab.save())
        self.tab.btn_undo.invoke()
        self.assertEqual(self.tab.edited(), [])

    def test_presets_leave_the_equipment_alone(self):
        self.config.set("params_ouster64.yaml")
        self.set("imuTopic", "/mine/imu")
        self.tab.use_preset("Medium accuracy, fast")
        self.assertTrue(self.tab.save())
        saved, fast = load(self.dir / "params_ouster64.yaml"), load(CONFIG / "params_med_accuracy_fast.yaml")
        self.assertEqual((saved["N_SCAN"], saved["sensor"], saved["imuTopic"]), (64, "ouster", "/mine/imu"))
        for name in SETTINGS:
            if not SETTINGS[name].hardware and name in fast:
                self.assertEqual(saved[name], fast[name], name)
        self.tab.use_preset(tab_module.ORIGINAL)
        self.tab.save()
        self.assertEqual(load(self.dir / "params_ouster64.yaml"), load(CONFIG / "params_ouster64.yaml"))
        self.assertEqual({f for _, f in PRESETS} - {f.name for f in FILES}, set())

    def test_save_as(self):
        self.set("z_tollerance", "2")
        with mock.patch.object(tab_module.simpledialog, "askstring", return_value="garage"):
            self.tab.save_as()
        self.assertEqual((self.added, self.config.get()), (["params_garage.yaml"], "params_garage.yaml"))
        self.assertEqual(load(self.dir / "params_garage.yaml")["z_tollerance"], 2.0)
        self.assertEqual(self.path.read_text(), (CONFIG / "params.yaml").read_text())
        for bad in ("garage", "../x", "a b"):
            with mock.patch.object(tab_module.simpledialog, "askstring", return_value=bad):
                self.tab.save_as()
        self.assertEqual((self.box.showerror.call_count, len(self.added)), (3, 1))

    def test_choosing_another_file_asks_first(self):
        for answer, chosen, value in ((None, "params.yaml", 0.2), (False, "params_ouster64.yaml", 0.2)):
            self.config.set("params.yaml")
            self.set("mappingSurfLeafSize", "0.35")
            self.box.askyesnocancel.return_value = answer
            self.config.set("params_ouster64.yaml")
            self.assertEqual((self.config.get(), self.tab.name), (chosen, chosen))
            self.assertEqual(load(self.path)["mappingSurfLeafSize"], value)
        self.config.set("params.yaml")
        self.set("mappingSurfLeafSize", "0.35")
        self.box.askyesnocancel.return_value = True
        self.config.set("params_ouster64.yaml")
        self.assertEqual((self.tab.name, self.tab.vars["N_SCAN"].get()), ("params_ouster64.yaml", "64"))
        self.assertEqual(load(self.path)["mappingSurfLeafSize"], 0.35)

    def test_text_for_a_run_has_unsaved_changes(self):
        self.assertEqual(self.tab.current_text(), self.path.read_text())
        self.set("lidarMaxRange", "80")
        self.assertIn("lidarMaxRange: 80.0 ", self.tab.current_text())
        self.assertEqual(load(self.path)["lidarMaxRange"], 1000.0)
        self.set("lidarMaxRange", "-1")
        with self.assertRaises(ValueError):
            self.tab.current_text()
        self.path.write_text("nothing")
        self.tab.refresh()
        with self.assertRaises(ParamsError):
            self.tab.current_text()

    def test_change_made_elsewhere_is_kept(self):
        self.set("numberOfCores", "8")
        self.path.write_text(self.path.read_text().replace("N_SCAN: 16", "N_SCAN: 32"))
        self.tab.refresh()
        self.assertEqual(self.tab.edited(), ["numberOfCores"])
        self.path.write_text(self.path.read_text().replace("imuGravity: 9.80511", "imuGravity: 9.81"))
        self.tab.save()
        saved = load(self.path)
        self.assertEqual((saved["N_SCAN"], saved["numberOfCores"], saved["imuGravity"]), (32, 8, 9.81))

    def test_broken_files(self):
        text = self.path.read_text()
        self.path.write_text(text.replace("lidarMaxRange: 1000.0", "lidarMaxRange: 80"))
        self.tab.refresh()
        self.assertIn("ROS 2 refuses", self.tab.status["text"])
        self.tab.btn_save.invoke()
        self.assertEqual(ParamsFile(self.path).refused(), [])
        for broken, says in (("nothing", "not a LIO-SAM"), (text.replace("N_SCAN: 16", "N_SCAN: [16]"), "wrong form"),
                             (text.replace("N_SCAN: 16", "N_SCAN: many"), "not a number")):
            self.path.write_text(broken)
            self.tab.refresh()
            self.assertIn(says, self.tab.status["text"])
            self.assertEqual(self.state(self.tab.btn_save), "disabled")
            self.assertEqual(self.path.read_text(), broken)
        self.path.write_text(text)
        self.tab.refresh()
        self.assertEqual(self.tab.edited(), [])


@unittest.skipUnless(display() and not INSTALLED, "no display, or no source code")
class StudioTest(Folder):
    """The whole app, in a folder laid out as in the image."""

    def setUp(self):
        super().setUp()
        self.app_dir = self.dir / "app folder"
        shutil.copytree(UPSTREAM / "app", self.app_dir / "app")
        shutil.copytree(CONFIG, self.app_dir / "config")
        shutil.copytree(REPO / "plugins", self.app_dir / "plugins")
        shutil.copy(UPSTREAM / "lio_sam_gui.py", self.app_dir)
        shutil.copytree(REPO / "image/scripts", self.app_dir / "scripts")
        self.bag = make_ros2(self.dir / "some" / "bag")

    def open(self):
        for name in ("lio_sam_gui", "lio_sam_studio"):
            sys.modules.pop(name, None)
        paths = [str(self.app_dir), str(self.app_dir / "app")]
        with mock.patch.dict(os.environ, {"LIO_SAM_CONFIG_DIR": str(self.dir), "HOME": str(self.dir)}), \
                mock.patch.object(sys, "path", paths + sys.path):
            import lio_sam_gui
            import lio_sam_studio
        root = tk.Tk()
        self.addCleanup(lambda: self.alive(root) and root.destroy())
        hub = lio_sam_studio.StudioHub(root)
        hub.open_tool("survey", lio_sam_gui.LIOSAMApp)
        app = hub.windows["survey"][1]
        app.bag_path_var.set(str(self.bag))
        app.run_slam_pipeline = mock.Mock()
        self.box = mock.patch.object(lio_sam_gui, "messagebox").start()
        self.tab_box = mock.patch.object(tab_module, "messagebox").start()
        self.addCleanup(mock.patch.stopall)
        return root, hub, app, Path(lio_sam_gui.RUN_SETTINGS)

    @staticmethod
    def alive(root):
        try:
            return bool(root.winfo_exists())
        except tk.TclError:
            return False

    def test_run_uses_the_values_as_shown(self):
        root, _, app, run = self.open()
        app.advanced.vars["lidarMaxRange"].set("nothing")
        app.start_slam()
        self.box.showerror.assert_called_once()
        self.assertFalse(run.exists())
        app.advanced.vars["lidarMaxRange"].set("80")
        app.start_slam()
        self.assertEqual((load(run)["lidarMaxRange"], load(self.path)["lidarMaxRange"]), (80.0, 1000.0))
        self.assertIn("params.yaml and unsaved changes", app.console.get("1.0", tk.END))

    def test_closing_asks_about_unsaved_changes(self):
        root, hub, app, _ = self.open()
        app.advanced.vars["z_tollerance"].set("3")
        self.tab_box.askyesnocancel.return_value = None
        hub.close_tool("survey")
        hub.quit()
        self.assertTrue(self.alive(root) and "survey" in hub.windows)
        self.tab_box.askyesnocancel.return_value = True
        hub.close_tool("survey")
        self.assertEqual((hub.windows, load(self.path)["z_tollerance"]), ({}, 3.0))

    def test_imported_recording_chooses_its_settings(self):
        _, _, app, _ = self.open()
        (self.dir / "lio_sam_settings.txt").write_text("params_ouster64.yaml")
        app._use_converted(str(self.dir))
        self.assertEqual(app.advanced.vars["N_SCAN"].get(), "64")

    def test_works_without_the_plugin(self):
        shutil.rmtree(self.app_dir / "plugins/params")
        _, hub, app, run = self.open()
        self.assertIsNone(app.advanced)
        app.start_slam()
        self.assertEqual(run.read_text(), self.path.read_text())
        app.lio_process = app.bag_process = None
        hub.quit()


if __name__ == "__main__":
    unittest.main()
