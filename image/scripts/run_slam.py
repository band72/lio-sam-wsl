#!/usr/bin/env python3
"""Make a map from a ROS 2 recording, without the app.

usage: lio-sam-slam BAG [--config NAME_OR_FILE] [--out FOLDER] [--rate R] [--seconds S] [--ply] [--las] [--rviz]

The map, the path and a log are written to FOLDER, which must not exist yet.
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
MAPPED = re.compile(r"mapOptimization.*scan2MapOptimization: .*before:")
DIED = re.compile(r"process has died.*")


def find_config(name):
    for path in (Path(name), Path(os.environ.get("LIO_SAM_CONFIG_DIR", ".")) / name):
        if path.is_file():
            return path.resolve()
    sys.exit(f"error: no settings file {name}")


class Log:
    """The launch log, read a bit at a time, because it grows to many megabytes."""

    def __init__(self, path):
        self.file, self.scans, self.died, self.rest = open(path, errors="replace"), 0, [], ""

    def update(self):
        *lines, self.rest = (self.rest + self.file.read()).split("\n")
        for line in lines:
            self.scans += bool(MAPPED.search(line))
            if DIED.search(line):
                self.died.append(line.strip())
        return self


def stop(process):
    for sig, wait in ((signal.SIGINT, 10), (signal.SIGKILL, 5)):
        try:
            os.killpg(process.pid, sig)
            process.wait(wait)
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


def main():
    parser = argparse.ArgumentParser(prog="lio-sam-slam", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bag", type=Path)
    parser.add_argument("--config", default="params.yaml", help="settings file, or its name in LIO-SAM's config folder")
    parser.add_argument("--out", type=Path, help="default: a new folder in LIO-SAM's maps folder")
    parser.add_argument("--rate", type=float, default=0.4, help="1.0 is real time; too fast loses scans (default 0.4)")
    parser.add_argument("--seconds", type=float, help="use only the first S seconds of the recording")
    parser.add_argument("--ply", action="store_true", help="also write the map as PLY")
    parser.add_argument("--las", action="store_true", help="also write the map as LAS")
    parser.add_argument("--rviz", action="store_true", help="show the map while it is built")
    args = parser.parse_args()

    config = find_config(args.config)
    if not args.bag.exists():
        sys.exit(f"error: no recording {args.bag}")
    out = args.out or Path(os.environ.get("LIO_SAM_MAPS_DIR", ".")) / f"{args.bag.stem}_{time.strftime('%Y%m%d_%H%M%S')}"
    if out.exists():
        sys.exit(f"error: {out} already exists")

    # Its own ROS 2 channel, so that the app or another run at the same time cannot mix in its scans.
    os.environ["ROS_DOMAIN_ID"] = str(1 + os.getpid() % 100)

    # LIO-SAM deletes and recreates the folder it saves to, always under $HOME, so give it one of its own.
    cache = Path.home() / ".cache/lio-sam"
    cache.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=cache))
    launch = None
    try:
        with open(work / "log.txt", "w") as f:
            launch = subprocess.Popen(["ros2", "launch", "lio_sam", "run.launch.py", f"params_file:={config}",
                                       f"rviz:={'true' if args.rviz else 'false'}"], stdout=f, stderr=subprocess.STDOUT,
                                      stdin=subprocess.DEVNULL, start_new_session=True)
        log = Log(work / "log.txt")
        time.sleep(5)  # the nodes start and find each other
        play = subprocess.Popen([sys.executable, SCRIPTS / "play_bag.py", args.bag, config, "--rate", str(args.rate),
                                 *(["--seconds", str(args.seconds)] if args.seconds else [])],
                                stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            while play.poll() is None and not log.update().died and launch.poll() is None:
                print(f"\rscans mapped: {log.scans} ", end="", flush=True)
                time.sleep(1)
        finally:
            stop(play)
        problem = None
        if log.died or launch.poll() is not None:
            problem = "LIO-SAM stopped: " + "; ".join(log.died or ["see the log"])
        elif play.returncode != 0:
            problem = "the recording could not be played"
        else:
            scans, quiet = -1, time.monotonic()
            while time.monotonic() - quiet < 5:  # until the mapper has caught up
                time.sleep(0.5)
                if log.update().scans != scans:
                    scans, quiet = log.scans, time.monotonic()
            print(f"\rscans mapped: {log.scans} ")
            if log.died:
                problem = "LIO-SAM stopped: " + "; ".join(log.died)
            elif not log.scans:
                problem = "no scans were mapped; check the topics, sensor and N_SCAN in the settings file"
        if not problem:
            relative = "/" + str((work / "map").relative_to(Path.home()))
            saved = subprocess.run(["ros2", "service", "call", "/lio_sam/save_map", "lio_sam/srv/SaveMap",
                                    f"{{resolution: 0.0, destination: '{relative}'}}"],
                                   capture_output=True, text=True, timeout=600)
            if "success=True" not in saved.stdout or not (work / "map/GlobalMap.pcd").is_file():
                problem = f"the map could not be saved: {(saved.stdout + saved.stderr).strip()[-500:]}"
        if problem:
            kept = Path(tempfile.gettempdir()) / f"lio-sam-{work.name}.log"
            shutil.copy(work / "log.txt", kept)
            sys.exit(f"error: {problem}\nlog: {kept}")
        shutil.copy(config, work / "map/params.yaml")
        shutil.move(work / "log.txt", work / "map/log.txt")
        for wanted, script, name in ((args.ply, "pcd_to_ply.py", "GlobalMap.ply"), (args.las, "pcd_to_las.py", "GlobalMap.las")):
            if wanted:
                subprocess.run([sys.executable, SCRIPTS / script, work / "map/GlobalMap.pcd", work / "map" / name], check=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(work / "map", out)
        print(f"map: {out}")
    finally:
        if launch:
            stop(launch)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
