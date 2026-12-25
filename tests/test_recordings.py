"""Tests of plugins/recordings and how the app opens recordings. The window tests need a display and are skipped without one.

usage: python3 tests/test_recordings.py     (UPSTREAM as in test_params.py)
"""
import os
import shutil
import sqlite3
import struct
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import yaml

INSTALLED = os.environ.get("LIO_SAM_ROOT")
REPO = Path(INSTALLED or Path(__file__).resolve().parent.parent)
UPSTREAM = Path(os.environ.get("UPSTREAM") or INSTALLED or REPO / "upstream")
sys.path.insert(0, str(REPO))
from plugins.recordings import files  # noqa: E402
from plugins.recordings.files import CLOUD, IMU, ROS1, ROS2, RecordingError, find, inspect, linux_path, shown_path  # noqa: E402
from plugins.recordings.picker import Picker  # noqa: E402

TOPICS = {"/points_raw": CLOUD, "/imu_correct": IMU}


def make_ros1(path, index=5000, size=6000):
    fields = b"".join(struct.pack("<I", len(f)) + f for f in (b"index_pos=" + struct.pack("<Q", index), b"conn_count=" + struct.pack("<I", 2)))
    data = b"#ROSBAG V2.0\n" + struct.pack("<I", len(fields)) + fields
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data + b" " * (size - len(data)))
    return path


def make_ros2(folder, topics=TOPICS, count=10):
    folder.mkdir(parents=True)
    with sqlite3.connect(folder / "bag_0.db3") as db:
        db.execute("CREATE TABLE messages (data BLOB)")
        db.executemany("INSERT INTO messages VALUES (?)", [(b"x" * 3000,)] * 20)
    db.close()
    info = {"relative_file_paths": ["bag_0.db3"], "duration": {"nanoseconds": 5 * 10**9}, "topics_with_message_count": [
        {"message_count": count, "topic_metadata": {"name": n, "type": t}} for n, t in topics.items()]}
    (folder / "metadata.yaml").write_text(yaml.safe_dump({"rosbag2_bagfile_information": info}))
    return folder


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def problem(self, path, says):
        found = inspect(str(path)).problem
        self.assertIn(says, found or "no problem")

    def refused(self, path, says):
        with self.assertRaises(RecordingError) as e:
            inspect(str(path))
        self.assertIn(says, str(e.exception))


class FilesTest(Folder):
    def test_good_recordings(self):
        r = inspect(str(make_ros1(self.dir / "a.bag")))
        self.assertEqual((r.kind, r.problem, r.size), (ROS1, None, 6000))
        folder = make_ros2(self.dir / "b")
        for path in (folder, folder / "bag_0.db3", folder / "metadata.yaml"):  # any of them means the whole recording
            r = inspect(str(path))
            self.assertEqual((r.path, r.kind, r.problem, r.seconds, r.topics), (str(folder), ROS2, None, 5, TOPICS))
        shutil.copy(folder / "bag_0.db3", self.dir / "alone.db3")
        r = inspect(str(self.dir / "alone.db3"))
        self.assertEqual((r.kind, r.problem, r.topics), (ROS2, None, None))
        (self.dir / "c.mcap").write_bytes(files.MCAP_MAGIC + b"data" + files.MCAP_MAGIC)
        self.assertIsNone(inspect(str(self.dir / "c.mcap")).problem)

    def test_bad_ros1(self):
        self.problem(make_ros1(self.dir / "half.bag", index=9000), "Incomplete")
        self.problem(make_ros1(self.dir / "open.bag", index=0), "Not finished")
        self.problem(make_ros1(self.dir / "none.bag", index=6000), "no messages")
        self.problem(make_ros1(self.dir / "x.bag.active"), "still being recorded")
        for name, data, says in (("empty.bag", b"", "empty"), ("web.bag", b"<html>", "Not a ROS"), ("old.bag", b"#ROSBAG V1.2\n", "very old"),
                                 ("cut.bag", b"#ROSBAG V2.0\n\x45", "Damaged"), ("wild.bag", b"#ROSBAG V2.0\n" + b"\xff" * 5000, "Damaged")):
            (self.dir / name).write_bytes(data)
            self.problem(self.dir / name, says)

    def test_bad_ros2(self):
        folder = make_ros2(self.dir / "cut")
        data = (folder / "bag_0.db3").read_bytes()
        (folder / "bag_0.db3").write_bytes(data[:len(data) // 2])
        self.problem(folder, "incomplete")
        (folder / "bag_0.db3").write_bytes(b"")
        self.problem(folder, "is empty")
        (folder / "bag_0.db3").unlink()
        self.problem(folder, "missing: bag_0.db3")
        for text in ("", "a: [", "rosbag2_bagfile_information: 3", "\x00"):
            folder = make_ros2(self.dir / f"meta{len(text)}")
            (folder / "metadata.yaml").write_text(text)
            self.problem(folder, "damaged")
        self.problem(make_ros2(self.dir / "nothing", count=0), "no messages")
        (self.dir / "cut.mcap").write_bytes(files.MCAP_MAGIC + b"data")
        self.problem(self.dir / "cut.mcap", "incomplete")

    def test_not_recordings(self):
        self.refused(self.dir, "no ROS 2 recording")
        self.refused(self.dir / "gone.bag", "not there")
        self.refused("/mnt/q/gone.bag", "Drive Q: is not available")
        (self.dir / "a.txt").write_text("a")
        self.refused(self.dir / "a.txt", "not a recording")
        (self.dir / "metadata.yaml").write_text("name: something else")  # other programs use this name too
        self.refused(self.dir, "no ROS 2 recording")
        locked = make_ros1(self.dir / "locked.bag")
        with mock.patch.object(files, "open", side_effect=PermissionError(13, "no"), create=True):
            self.refused(locked, "does not allow")

    def test_paths(self):
        for typed, path in ((r"D:\my bags\a.bag", "/mnt/d/my bags/a.bag"), ('"C:\\x"', "/mnt/c/x"), ("c:/x/../y/", "/mnt/c/y"), ("E:", "/mnt/e"),
                            (r"\\wsl.localhost\LIO-SAM-Studio\home\lio", "/home/lio"), (r"\\wsl$\X\a", "/a"), (" /a/b ", "/a/b")):
            self.assertEqual(linux_path(typed), path)
        for bad in ("", "  ", '""', r"\\server\share\a.bag", "a\nb", "a\0b"):
            with self.assertRaises(RecordingError):
                linux_path(bad)
        self.assertEqual((shown_path("/mnt/d/my bags/a.bag"), shown_path("/mnt/c"), shown_path("/home/x")), ("D:\\my bags\\a.bag", "C:\\", "/home/x"))

    def test_find(self):
        make_ros1(self.dir / "a.BAG")
        make_ros1(self.dir / "sub/b.bag", index=9000)
        make_ros2(self.dir / "sub/c")
        make_ros1(self.dir / "1/2/3/deep.bag")
        make_ros1(self.dir / ".hidden/h.bag")
        (self.dir / "notes.txt").write_text("a")
        folders, recordings, note = find(str(self.dir))
        self.assertEqual([os.path.basename(f) for f in folders], ["1", "sub"])
        self.assertEqual({os.path.relpath(r.path, self.dir): bool(r.problem) for r in recordings}, {"a.BAG": False, "sub/b.bag": True, "sub/c": False})
        self.assertEqual(note, "")
        folders, recordings, _ = find(str(self.dir / "sub"))
        self.assertEqual((folders, len(recordings)), ([], 2))  # c is a recording, not also a folder
        self.assertIn("not everything", find(str(self.dir), seconds=-1)[2])
        with self.assertRaises(RecordingError):
            find(str(self.dir / "gone"))

    def test_find_skips_what_it_cannot_read(self):
        make_ros1(self.dir / "a.bag")
        (self.dir / "locked").mkdir()
        scan = os.scandir

        def scandir(path):
            if str(path).endswith("locked"):
                raise PermissionError(13, "no")
            return scan(path)
        with mock.patch.object(files.os, "scandir", scandir):
            _, recordings, note = find(str(self.dir))
        self.assertEqual((len(recordings), note), (1, "1 folders or files could not be read."))


def display():
    try:
        tk.Tk().destroy()
        return True
    except tk.TclError:
        return False


def wait(root, done, seconds=10):
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        root.update()
        time.sleep(0.01)


@unittest.skipUnless(display(), "no display")
class PickerTest(Folder):
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.opened = []

    def show(self, folder):
        self.picker = Picker(self.root, str(folder), [("Test", str(self.dir))], self.opened.append)
        self.settle()

    def settle(self):
        wait(self.root, lambda: self.picker.detail["text"] != "Searching…")

    def select(self, name):
        tree = self.picker.tree
        row = next(r for r in tree.get_children() if tree.item(r, "text").endswith(name))
        tree.selection_set(row)
        self.root.update()

    def test_shows_and_opens(self):
        make_ros1(self.dir / "good.bag")
        make_ros1(self.dir / "half.bag", index=9000)
        make_ros2(self.dir / "sub/two")
        self.show(self.dir)
        self.assertIn("2 recordings found. 1 cannot be used", self.picker.detail["text"])
        self.select("half.bag")
        self.assertIn("Incomplete", self.picker.detail["text"])
        self.assertEqual(self.picker.btn_open["state"], "disabled")
        self.picker.open()
        self.assertEqual(self.opened, [])
        self.select("📁 sub")
        self.picker.open()
        self.settle()
        self.assertEqual(self.picker.folder, str(self.dir / "sub"))
        self.select("two")
        self.assertIn("lidar: /points_raw; IMU: /imu_correct", self.picker.detail["text"])
        self.picker.open()
        self.assertEqual([r.path for r in self.opened], [str(self.dir / "sub/two")])
        self.assertFalse(self.picker.winfo_exists())

    def test_says_when_there_is_nothing(self):
        self.show(self.dir)
        self.assertIn("No recordings here", self.picker.detail["text"])
        self.picker.go(str(self.dir / "gone"))
        self.settle()
        self.assertIn("cannot be opened", self.picker.detail["text"])
        with mock.patch("plugins.recordings.picker.find", side_effect=ValueError("strange")):
            self.picker.go(str(self.dir))
            self.settle()
        self.assertIn("strange", self.picker.detail["text"])
        self.picker.path.set(r"\\server\x")
        self.picker.go_typed()
        self.assertIn("network", self.picker.detail["text"])


@unittest.skipUnless(display() and ((UPSTREAM / "lio_sam_gui.py").is_file() and "Open recording" in (UPSTREAM / "lio_sam_gui.py").read_text(encoding="utf-8")),
                     "no display, or upstream/ without patches/")
class AppTest(Folder):
    def setUp(self):
        super().setUp()
        app_dir = self.dir / "app folder"
        app_dir.mkdir()
        for name, source in (("config", UPSTREAM / "config"), ("plugins", REPO / "plugins"),
                             ("scripts", REPO / "scripts" if INSTALLED else REPO / "image/scripts")):
            shutil.copytree(source, app_dir / name)
        shutil.copy(UPSTREAM / "lio_sam_gui.py", app_dir)
        sys.modules.pop("lio_sam_gui", None)
        with mock.patch.dict(os.environ, {"LIO_SAM_CONFIG_DIR": str(app_dir / "config"), "LIO_SAM_BAGS_DIR": str(self.dir), "HOME": str(self.dir)}), \
                mock.patch.object(sys, "path", [str(app_dir), *sys.path]):
            import lio_sam_gui
        self.gui, self.scripts = lio_sam_gui, app_dir / "scripts"
        self.box = mock.patch.object(lio_sam_gui, "messagebox").start()
        self.addCleanup(mock.patch.stopall)
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.app = lio_sam_gui.LIOSAMApp(self.root)
        self.app.run_slam_pipeline = mock.Mock()

    def error(self):
        text = self.box.showerror.call_args[0][1] if self.box.showerror.called else ""
        self.box.reset_mock()
        return text

    def start(self, path):
        self.app.bag_path_var.set(str(path))
        self.app.start_slam()
        self.root.update()
        return self.error()

    def test_start_checks_the_recording(self):
        self.assertIn("Choose a recording", self.start(""))
        self.assertIn("not there", self.start(self.dir / "gone"))
        broken = make_ros2(self.dir / "broken")
        (broken / "bag_0.db3").unlink()
        self.assertIn("missing", self.start(broken))
        self.assertIn("does not fit this recording", self.start(make_ros2(self.dir / "other", {"/lidar": CLOUD, "/imu_correct": IMU})))
        self.app.run_slam_pipeline.assert_not_called()
        self.assertEqual(self.app.btn_run["state"], "normal")
        good = make_ros2(self.dir / "good")
        self.assertEqual(self.start(good / "bag_0.db3"), "")
        self.app.run_slam_pipeline.assert_called_once_with(str(good), 0.4)

    def test_remembers_the_folder(self):
        self.app._opened(inspect(str(make_ros2(self.dir / "place/good"))))
        self.assertEqual(self.app._start_folder(), str(self.dir / "place"))
        shutil.rmtree(self.dir / "place")
        self.assertEqual(self.app._start_folder(), str(self.dir))
        Path(self.gui.LAST_FOLDER).write_bytes(b"\xff\x00")
        self.assertEqual(self.app._start_folder(), str(self.dir))

    def convert(self, script, answer=True):
        """Opens a ROS 1 recording with another program in place of the importer."""
        (self.scripts / "import_ros1_bag.py").write_text("import sys, os, time, signal\nout = sys.argv[3]\n" + script)
        self.box.askokcancel.return_value = answer
        self.app._opened(inspect(str(make_ros1(self.dir / "old.bag"))))

    def finish(self):
        wait(self.root, lambda: self.app.import_process is None)

    def test_convert(self):
        make_ros2(self.dir / "ready")
        self.convert("print('PROGRESS x')\nprint('PROGRESS 50')\nos.rename(os.path.dirname(out) + '/ready', out)")
        self.assertEqual((self.app.btn_run["state"], self.app.btn_stop["state"]), ("disabled", "normal"))
        self.finish()
        self.assertEqual(self.app.bag_path_var.get(), str(self.dir / "old_ros2"))
        self.assertEqual((self.app.btn_run["state"], self.app.btn_stop["state"], self.error()), ("normal", "disabled", ""))
        self.convert("sys.exit('must not run again')")
        self.assertIsNone(self.app.import_process)
        (self.dir / "old_ros2/bag_0.db3").unlink()
        self.convert("")
        self.assertIn("converted before, but", self.error())

    def test_convert_fails(self):
        self.convert("sys.exit('ERROR: no lidar')")
        self.finish()
        self.assertIn("could not be converted", self.error())
        self.assertIn("ERROR: no lidar", self.app.console.get("1.0", tk.END))
        self.assertEqual((self.app.btn_run["state"], self.app.bag_path_var.get()), ("normal", ""))
        self.convert("", answer=False)
        self.assertIsNone(self.app.import_process)
        with mock.patch.object(self.gui.shutil, "disk_usage", return_value=mock.Mock(free=100)):
            self.convert("")
        self.assertIn("Not enough free space", self.error())
        with mock.patch.object(self.gui.os, "access", return_value=False):
            self.convert("")
        self.assertIn("nothing can be written", self.error())

    def test_convert_cancelled(self):
        self.convert("signal.signal(signal.SIGTERM, lambda *_: (os.rmdir(out), sys.exit(1)))\nos.mkdir(out)\ntime.sleep(60)")
        wait(self.root, (self.dir / "old_ros2").is_dir)
        process = self.app.import_process
        self.app.stop_all()
        self.assertIsNotNone(process.poll())
        for _ in range(20):
            self.root.update()
            time.sleep(0.01)
        self.assertFalse((self.dir / "old_ros2").exists())
        self.assertEqual((self.app.btn_run["state"], self.app.btn_import["state"], self.error()), ("normal", "normal", ""))

    def test_save_can_be_tried_again_after_an_error(self):
        with mock.patch.object(self.app, "_save_and_convert", side_effect=ValueError("strange")), mock.patch.object(self.gui.traceback, "print_exc"):
            self.app.save_map()
            self.assertEqual(self.app.btn_save["state"], "disabled")
            wait(self.root, lambda: self.app.btn_save["state"] == "normal")
        self.assertIn("ValueError: strange", self.app.console.get("1.0", tk.END))

    def test_unexpected_errors_are_shown(self):
        self.root.after(0, lambda: 1 / 0)
        with mock.patch.object(self.gui.traceback, "print_exception"):
            self.root.update()
        self.assertIn("ZeroDivisionError", self.error())


if __name__ == "__main__":
    unittest.main()
