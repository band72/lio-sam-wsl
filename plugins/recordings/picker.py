"""The Open recording window: the recordings in a folder and the folders in it, with what is wrong with those that cannot be used."""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from .files import CLOUD, IMU, ROS1, RecordingError, find, linux_path, shown_path, size_text


def text(value):
    """File names can have bytes that are not text, which Tk cannot show."""
    return str(value).encode("utf-8", "replace").decode("utf-8")


class Picker(tk.Toplevel):
    """Calls opened(recording) when the user has chosen one that can be used."""

    def __init__(self, parent, start, places, opened):
        super().__init__(parent)
        self.title("Open recording")
        self.geometry("960x560")
        self.transient(parent)
        self.opened, self.places, self.folder = opened, dict(places), None
        self.rows, self.search, self.results, self.timer = {}, 0, queue.Queue(), None

        top = tk.Frame(self, padx=10, pady=8)
        top.pack(fill=tk.X)
        tk.Label(top, text="Look in:").pack(side=tk.LEFT)
        self.place = ttk.Combobox(top, values=list(self.places), state="readonly", width=14)
        self.place.pack(side=tk.LEFT, padx=5)
        self.place.bind("<<ComboboxSelected>>", lambda _: self.go(self.places[self.place.get()]))
        tk.Button(top, text="⬆ Up", command=self.up).pack(side=tk.LEFT)
        self.path = tk.StringVar(self)
        entry = tk.Entry(top, textvariable=self.path)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        entry.bind("<Return>", lambda _: self.go_typed())
        tk.Button(top, text="Go", command=self.go_typed).pack(side=tk.LEFT)

        bottom = tk.Frame(self, padx=10, pady=8)
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        self.btn_open = tk.Button(bottom, text="Open", width=10, state=tk.DISABLED, command=self.open)
        self.btn_open.pack(side=tk.RIGHT)
        tk.Button(bottom, text="Cancel", command=self.destroy).pack(side=tk.RIGHT, padx=5)
        self.detail = tk.Label(bottom, anchor="w", justify=tk.LEFT, height=3, wraplength=720)
        self.detail.pack(side=tk.LEFT, fill=tk.X, expand=True)

        middle = tk.Frame(self, padx=10)
        middle.pack(fill=tk.BOTH, expand=True)
        columns = (("type", "Type", 70), ("size", "Size", 90), ("date", "Date", 165), ("state", "", 260))
        self.tree = ttk.Treeview(middle, columns=[c for c, _, _ in columns], selectmode="browse")
        self.tree.heading("#0", text="Recording or folder", anchor="w")
        self.tree.column("#0", width=380)
        for name, title, width in columns:
            self.tree.heading(name, text=title, anchor="w")
            self.tree.column(name, width=width, stretch=name == "state")
        bar = ttk.Scrollbar(middle, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.tag_configure("bad", foreground="#b00020")
        self.tree.tag_configure("folder", foreground="gray30")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self._selected())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.open())
        self.tree.bind("<Return>", lambda _: self.open())
        self.bind("<Escape>", lambda _: self.destroy())

        self.go(start)
        self._poll()
        self.wait_visibility()
        self.grab_set()
        self.tree.focus_set()

    # --- Going to a folder; the search runs beside the window, because a slow drive would freeze it
    def go(self, folder):
        self.folder = folder
        self.search += 1
        number = self.search
        self.path.set(text(shown_path(folder)))
        self.place.set(next((name for name, path in self.places.items() if path == folder), ""))
        self._clear()
        self._say("Searching…")

        def run():
            try:
                result = find(folder, cancelled=lambda: self.search != number)
            except RecordingError as e:
                result = e
            except Exception as e:  # whatever is wrong with a drive, the window must say so and not wait for ever
                result = RecordingError(f"This folder cannot be searched: {e}")
            self.results.put((number, result))

        threading.Thread(target=run, daemon=True).start()

    def go_typed(self):
        try:
            path = linux_path(self.path.get())
        except RecordingError as e:
            self._say(str(e), bad=True)
            return
        self.go(path if os.path.isdir(path) or not os.path.exists(path) else os.path.dirname(path))

    def up(self):
        self.go(os.path.dirname(self.folder))

    def destroy(self):
        self.search += 1  # ends a search
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        super().destroy()

    def _poll(self):
        try:
            while True:
                number, result = self.results.get_nowait()
                if number == self.search:
                    self._show(result)
        except queue.Empty:
            pass
        self.timer = self.after(100, self._poll)

    def _clear(self):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        self.btn_open.config(state=tk.DISABLED)

    def _show(self, result):
        self._clear()
        if isinstance(result, RecordingError):
            self._say(str(result), bad=True)
            return
        folders, recordings, note = result
        for r in sorted(recordings, key=lambda r: (bool(r.problem), -r.modified)):
            name = os.path.relpath(r.path, self.folder)
            row = self.tree.insert("", tk.END, text=text(os.path.basename(r.path) if name == "." else name), tags=("bad",) if r.problem else (), values=(
                r.kind, size_text(r.size), time.strftime("%Y-%m-%d %H:%M", time.localtime(r.modified)) if r.modified else "",
                "cannot be used" if r.problem else "will be converted first" if r.kind == ROS1 else "ready"))
            self.rows[row] = r
        for folder in folders:
            self.rows[self.tree.insert("", tk.END, text=text(f"📁 {os.path.basename(folder)}"), tags=("folder",), values=("folder",))] = folder
        usable = sum(not r.problem for r in recordings)
        found = f"{usable} recording{'s' * (usable != 1)} found." if recordings else \
            "No recordings here (.bag, .mcap or .db3). Choose another place above, or open a folder."
        if len(recordings) > usable:
            found += f" {len(recordings) - usable} cannot be used: select it to see why."
        self._say(f"{found} {note}")
        if recordings:
            first = self.tree.get_children()[0]
            self.tree.focus(first)

    # --- Choosing
    def _chosen(self):
        selected = self.tree.selection()
        return self.rows.get(selected[0]) if selected else None

    def _selected(self):
        chosen = self._chosen()
        if chosen is None:
            return
        if isinstance(chosen, str):
            self._say("Open this folder to see what is in it.")
        elif chosen.problem:
            self._say(chosen.problem, bad=True)
        elif chosen.kind == ROS1:
            self._say(f"A ROS 1 recording. It is converted once, which needs about {size_text(chosen.size)} of free space. The original is kept.")
        else:
            parts = [] if chosen.seconds is None else [f"{chosen.seconds:.0f} s"]
            for what, kind in (("lidar", CLOUD), ("IMU", IMU)):
                names = [n for n, k in (chosen.topics or {}).items() if k == kind]
                if chosen.topics is not None:
                    parts.append(f"{what}: {', '.join(names) or 'none'}")
            self._say("Ready. " + "; ".join(parts))
        self.btn_open.config(state=tk.NORMAL if isinstance(chosen, str) or not chosen.problem else tk.DISABLED)

    def open(self):
        chosen = self._chosen()
        if isinstance(chosen, str):
            self.go(chosen)
        elif chosen and not chosen.problem:
            self.destroy()
            self.opened(chosen)

    def _say(self, message, bad=False):
        self.detail.config(text=text(message), fg="#b00020" if bad else "black")
