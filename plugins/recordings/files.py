"""Finds recordings and tells, without reading them whole, whether they can be used."""
import os
import re
import struct
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional

import yaml

ROS1, ROS2 = "ROS 1", "ROS 2"
CLOUD, IMU = "sensor_msgs/msg/PointCloud2", "sensor_msgs/msg/Imu"
STORAGE = (".db3", ".mcap")  # of ROS 2; also with .zstd behind it when compressed
MCAP_MAGIC = b"\x89MCAP0\r\n"
SKIP = {"node_modules", "__pycache__", "$RECYCLE.BIN", "System Volume Information"}


class RecordingError(Exception):
    """Something cannot be opened; the text is for the user."""


@dataclass
class Recording:
    path: str  # the .bag file, the ROS 2 folder, or a single ROS 2 file
    kind: str
    size: int = 0
    modified: float = 0
    seconds: Optional[float] = None
    topics: Optional[dict] = None  # {name: type} of topics with messages; None if not known
    problem: Optional[str] = None  # why it cannot be used


def size_text(size):
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.1f} MB" if size >= 1e5 else f"{size / 1e3:.1f} kB"


def reason(error):
    return {PermissionError: "Windows or Linux does not allow it", FileNotFoundError: "it is not there any more"}.get(
        type(error), getattr(error, "strerror", None) or str(error))


def is_storage(name):
    return name.lower().removesuffix(".zstd").endswith(STORAGE)


# --- Paths: people type and paste Windows paths, Linux needs its own ------------------------------------------------

def linux_path(text):
    text = text.strip().strip("\"'").strip()
    if not text:
        raise RecordingError("Choose a recording first.")
    if "\0" in text or "\n" in text:
        raise RecordingError("That is not a path of one file or folder.")
    if m := re.match(r"([A-Za-z]):(?:[\\/]+(.*))?$", text):
        return os.path.normpath(f"/mnt/{m[1].lower()}/" + (m[2] or "").replace("\\", "/"))
    if m := re.match(r"\\\\wsl(?:\.localhost|\$)\\[^\\]+(.*)", text, re.I):
        return os.path.normpath(m[1].replace("\\", "/") or "/")
    if text.startswith("\\\\"):
        raise RecordingError("Folders on the network cannot be opened here. Copy the recording to a drive of this PC.")
    return os.path.abspath(os.path.expanduser(text))


def shown_path(path):
    if m := re.match(r"/mnt/([a-z])(/.*)?$", path):
        return m[1].upper() + ":" + (m[2] or "/").replace("/", "\\")
    return path


def places(lio_sam_home):
    """Where to start looking: [(name, folder)], the Windows user's Downloads first."""
    found = []
    if m := re.match(r"/mnt/[a-z]/Users/[^/]+", lio_sam_home, re.I):
        found += [(name, os.path.join(m[0], name)) for name in ("Downloads", "Desktop", "Documents")]
    found += [("LIO-SAM", lio_sam_home), ("Linux home", os.path.expanduser("~"))]
    found = [(name, path) for name, path in found if os.path.isdir(path)]
    try:
        with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
            drives = sorted({m[1] for line in f if (m := re.match(r"\S+ (/mnt/[a-z]) ", line))})
    except OSError:
        drives = []
    return found + [(f"Drive {path[-1].upper()}:", path) for path in drives]


# --- Checking one recording ------------------------------------------------------------------------------------------

def _ros1_problem(path, size):
    with open(path, "rb") as f:
        start = f.read(4096)
    if not start.startswith(b"#ROSBAG V"):
        return "Not a ROS recording, although its name ends in .bag."
    if not start.startswith(b"#ROSBAG V2.0\n"):
        return "Made by a very old ROS version. Convert it with 'rosbag fix' first."
    # The first record says where the index is, which is written last.
    try:
        at, fields = 17, {}
        end = at + struct.unpack_from("<I", start, 13)[0]
        while at < end:
            length = struct.unpack_from("<I", start, at)[0]
            name, _, value = start[at + 4:at + 4 + length].partition(b"=")
            fields[name] = value
            at += 4 + length
        index = struct.unpack("<Q", fields[b"index_pos"])[0]
    except (struct.error, KeyError):
        return "Damaged: its first part cannot be read. Download or copy it again."
    if index == 0:
        return "Not finished: the recorder was stopped before it could close the file. Repair it with 'rosbag reindex'."
    if index > size:
        return f"Incomplete: only {size_text(size)} of more than {size_text(index)} is here. Download or copy it again."
    if index == size:
        return "It has no messages, or its end is missing."
    return None


def _storage_problem(path):
    """What is wrong with a .db3 or .mcap file."""
    name, size = os.path.basename(path), os.path.getsize(path)
    if not size:
        return f"{name} is empty."
    if path.lower().endswith(".zstd"):
        return None
    with open(path, "rb") as f:
        start = f.read(100)
        f.seek(max(0, size - 8))
        end = f.read(8)
    if path.lower().endswith(".mcap"):
        if not start.startswith(MCAP_MAGIC):
            return f"{name} is not an MCAP recording."
        if end != MCAP_MAGIC:
            return f"{name} is incomplete. Download or copy it again; if the recorder was cut off, repair it with 'mcap recover'."
        return None
    if not start.startswith(b"SQLite format 3\0") or len(start) < 100:
        return f"{name} is not a ROS 2 recording."
    page, pages = struct.unpack_from(">H", start, 16)[0], struct.unpack_from(">I", start, 28)[0]
    if start[24:28] == start[92:96] and size < (65536 if page == 1 else page) * pages:
        return f"{name} is incomplete. Download or copy it again."
    return None


def _ros2_folder(folder):
    """The recording in a folder with metadata.yaml, or None if that file is about something else."""
    meta = os.path.join(folder, "metadata.yaml")
    recording = Recording(folder, ROS2, modified=os.path.getmtime(meta))
    try:
        with open(meta, encoding="utf-8") as f:
            text = f.read(50_000_000)
        info = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))["rosbag2_bagfile_information"]
        names = info["relative_file_paths"]
        topics = {t["topic_metadata"]["name"]: t["topic_metadata"]["type"] for t in info["topics_with_message_count"] if t["message_count"]}
        seconds = info["duration"]["nanoseconds"] / 1e9
        paths = []
        for name in names:
            inside = os.path.join(folder, name)  # old versions put the folder's name in front
            paths.append(inside if os.path.exists(inside) else os.path.join(folder, os.path.basename(name)))
    except (yaml.YAMLError, UnicodeDecodeError, KeyError, TypeError, AttributeError):
        if not any(is_storage(n) for n in os.listdir(folder)):
            return None
        recording.problem = "Its metadata.yaml is damaged. Copy the folder again, or repair it with 'ros2 bag reindex'."
        return recording
    recording.topics, recording.seconds = topics, seconds
    missing = [os.path.basename(p) for p in paths if not os.path.isfile(p)]
    recording.size = sum(os.path.getsize(p) for p in paths if os.path.isfile(p))
    if missing or not paths:
        recording.problem = f"Part of it is missing: {', '.join(missing[:3]) or 'the data'}. Copy the whole folder again."
    elif not topics:
        recording.problem = "It has no messages."
    else:
        recording.problem = next(filter(None, map(_storage_problem, paths)), None)
    return recording


def inspect(path):
    """The recording at a path, with what is wrong with it. Raises RecordingError if there is no recording."""
    where = shown_path(path)
    try:
        if os.path.isdir(path):
            recording = _ros2_folder(path) if os.path.isfile(os.path.join(path, "metadata.yaml")) else None
            if not recording:
                raise RecordingError(f"There is no ROS 2 recording in the folder\n{where}\n\nUse Open recording to see what is in it.")
            return recording
        if not os.path.exists(path):
            drive = re.match(r"/mnt/([a-z])(/|$)", path)
            if drive and not os.path.isdir(f"/mnt/{drive[1]}"):
                raise RecordingError(f"Drive {drive[1].upper()}: is not available. If it was connected after LIO-SAM Studio was started, "
                                     "close it, run 'wsl --shutdown' and open it again.")
            raise RecordingError(f"This is not there (any more):\n{where}")
        name = os.path.basename(path).lower()
        if name == "metadata.yaml" or is_storage(name):
            folder = os.path.dirname(path)
            if os.path.isfile(os.path.join(folder, "metadata.yaml")):
                recording = _ros2_folder(folder)
                if recording:
                    return recording
        stat = os.stat(path)
        recording = Recording(path, ROS2 if is_storage(name) else ROS1, stat.st_size, stat.st_mtime)
        if name.endswith(".active"):
            recording.problem = "Not finished: it is still being recorded, or the recorder was cut off. Repair it with 'rosbag reindex'."
        elif not name.endswith(".bag") and not is_storage(name):
            raise RecordingError(f"This is not a recording (.bag, .mcap or .db3):\n{where}")
        elif not stat.st_size:
            recording.problem = "The file is empty."
        else:
            recording.problem = _storage_problem(path) if is_storage(name) else _ros1_problem(path, stat.st_size)
        return recording
    except OSError as e:
        raise RecordingError(f"This cannot be read: {reason(e)}.\n{where}") from None


# --- Finding them ----------------------------------------------------------------------------------------------------

def find(folder, depth=2, seconds=10, cancelled=lambda: False):
    """(folders, recordings, note) in a folder; recordings also from folders inside it, `depth` levels down.

    Folders that cannot be read are skipped, and it stops after some seconds, because drives of Windows are slow.
    Raises RecordingError if the folder itself cannot be read.
    """
    folders, recordings, note, skipped = [], [], "", 0
    limit, queue = time.monotonic() + seconds, deque([(folder, 0)])
    while queue:
        current, level = queue.popleft()
        try:
            with os.scandir(current) as entries:
                entries = sorted(entries, key=lambda e: e.name.lower())
        except OSError as e:
            if not level:
                raise RecordingError(f"This folder cannot be opened: {reason(e)}.\n{shown_path(current)}") from None
            skipped += 1
            continue
        names = {e.name for e in entries}
        whole = None
        if "metadata.yaml" in names:
            try:
                whole = _ros2_folder(current)
            except OSError as e:
                whole = Recording(current, ROS2, problem=f"It cannot be read: {reason(e)}.")
            if whole:
                recordings.append(whole)
        for entry in entries:
            if cancelled():
                return folders, recordings, note
            if time.monotonic() > limit:
                return folders, recordings, "This folder is large, so not everything was searched. Open a folder in it to see more."
            try:
                if entry.is_dir():
                    if entry.name.startswith((".", "$")) or entry.name in SKIP:
                        continue
                    if not level:
                        folders.append(entry.path)
                    if level < depth and not entry.is_symlink():
                        queue.append((entry.path, level + 1))
                elif entry.name.lower().endswith((".bag", ".bag.active")) or (is_storage(entry.name) and not whole):
                    recordings.append(inspect(entry.path))
            except RecordingError as e:
                recordings.append(Recording(entry.path, ROS2 if is_storage(entry.name) else ROS1, problem=str(e).split("\n")[0]))
            except OSError:
                skipped += 1
    if skipped:
        note = f"{skipped} folders or files could not be read."
    # A ROS 2 folder is a recording, not a folder to go into.
    found = {r.path for r in recordings}
    return [f for f in folders if f not in found], recordings, note
