#!/usr/bin/env python3
"""Filesystem utilities, Thumbnail LRU Cache, Folder Tree & Async File Operations."""

import collections
import ctypes
import datetime
import os
import queue
import shutil
import stat
import subprocess
import threading
import time

from explorer.constants import *  # noqa: F401,F403
from explorer.sdl_gfx import sdl, img, SDL_Rect

# ---------------------------------------------------------------------------
# Filesystem Utilities
# ---------------------------------------------------------------------------
def fmt_size(num_bytes: int) -> str:
    if num_bytes < 0:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num_bytes < 1024 or unit == "TB":
            return f"{num_bytes:.0f} {unit}" if unit == "B" else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return ""


def get_battery_percent() -> int:
    try:
        with open(BATTERY_PATH, "r") as f:
            return max(0, min(100, int(f.read().strip())))
    except Exception:
        return -1


def get_drives() -> list[dict]:
    """Detect mounted drives on the Anbernic device for 'This PC'."""
    candidates = [
        ("SD Card (mmc:)", "/mnt/mmc", "sd"),
        ("SD2 (sdcard:)", "/mnt/sdcard", "sd"),
        ("USB Drive (usb:)", "/mnt/usb", "usb"),
        ("Root (/)", "/", "root"),
        ("Boot (/mnt/boot)", "/mnt/boot", "sys"),
    ]
    drives = []
    seen_devs = set()
    for label, path, dtype in candidates:
        if not os.path.isdir(path):
            continue
        try:
            st = os.stat(path)
            if path != "/" and st.st_dev in seen_devs:
                continue
            seen_devs.add(st.st_dev)
            usage = shutil.disk_usage(path)
            drives.append({
                "label": label,
                "path": path,
                "dtype": dtype,
                "total": usage.total,
                "used": usage.used,
                "free": usage.free,
            })
        except Exception:
            pass
    return drives


def get_default_pins() -> list[tuple[str, str]]:
    cands = [
        ("SD Card", "/mnt/mmc"),
        ("ROMS", "/mnt/mmc/ROMS"),
        ("Applications", "/mnt/mmc/MUOS/application"),
        ("Ports", "/mnt/mmc/ports"),
        ("Saves", "/mnt/mmc/MUOS/save"),
        ("Screenshots", "/mnt/mmc/MUOS/screenshot"),
    ]
    return [(lbl, p) for lbl, p in cands if os.path.isdir(p)]


def list_subdirs(path: str, show_hidden: bool = False) -> list[str]:
    try:
        out = []
        with os.scandir(path) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        out.append(entry.name)
                except OSError:
                    pass
        out.sort(key=lambda s: s.lower())
        return out
    except OSError:
        return []


def has_any_subdir(path: str, show_hidden: bool = False) -> bool:
    try:
        with os.scandir(path) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        return True
                except OSError:
                    pass
    except OSError:
        pass
    return False


def classify_file(name: str, is_dir: bool) -> tuple[str, str]:
    if is_dir:
        return "folder", "Folder"
    ext = os.path.splitext(name)[1].lower()
    if ext in IMG_EXTS:
        return "image", ext[1:].upper() + " Image"
    if ext in AUD_EXTS:
        return "audio", ext[1:].upper() + " Audio"
    if ext in ARC_EXTS:
        return "archive", ext[1:].upper() + " Archive"
    if ext == ".py":
        return "python", "Python"
    if ext == ".sh":
        return "script", "Shell Script"
    if ext == ".json":
        return "json", "JSON File"
    if ext in TXT_EXTS:
        return "text", (ext[1:].upper() + " File") if ext else "Text File"
    if ext in ROM_EXTS:
        return "rom", ext[1:].upper() + " ROM"
    return "file", (ext[1:].upper() + " File") if ext else "File"


def unique_dest_path(dest_dir: str, base_name: str) -> str:
    target = os.path.join(dest_dir, base_name)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(base_name)
    if os.path.isdir(target):
        stem, ext = base_name, ""
    idx = 2
    while True:
        cand = os.path.join(dest_dir, f"{stem} ({idx}){ext}")
        if not os.path.exists(cand):
            return cand
        idx += 1


# ---------------------------------------------------------------------------
# Thumbnail Cache for Icons Grid View (SDL2_image on main thread)
# ---------------------------------------------------------------------------
class ThumbCache:
    def __init__(self, renderer):
        self.rend = renderer
        self.cache = collections.OrderedDict()  # path -> (tex, w, h)
        self.failed = set()
        self.load_q = queue.Queue()
        self.queued = set()
        self.max_items = 96

    def get(self, path: str):
        if path in self.cache:
            self.cache.move_to_end(path)
            return self.cache[path]
        if path in self.failed:
            return None
        if path not in self.queued:
            try:
                if os.path.getsize(path) <= 6 * 1024 * 1024:
                    self.queued.add(path)
                    self.load_q.put(path)
                else:
                    self.failed.add(path)
            except OSError:
                self.failed.add(path)
        return None

    def pump(self, max_per_frame: int = 2):
        n = 0
        while n < max_per_frame:
            try:
                path = self.load_q.get_nowait()
            except queue.Empty:
                break
            self.queued.discard(path)
            if path in self.cache:
                continue
            tex = img.IMG_LoadTexture(self.rend, path.encode("utf-8", "ignore"))
            if tex:
                w, h = ctypes.c_int(0), ctypes.c_int(0)
                sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
                self.cache[path] = (tex, w.value, h.value)
                while len(self.cache) > self.max_items:
                    _, (old_t, _, _) = self.cache.popitem(last=False)
                    sdl.SDL_DestroyTexture(old_t)
            else:
                self.failed.add(path)
            n += 1

    def clear(self):
        for _, (t, _, _) in list(self.cache.items()):
            sdl.SDL_DestroyTexture(t)
        self.cache.clear()
        self.failed.clear()
        self.queued.clear()




class FileOpsMixin:
    """Folder tree sync, directory loading/sorting, async copy/move/delete/zip, audio preview."""

    def _get_subdirs_cached(self, path: str) -> list[str]:
        key = (path, self.show_hidden)
        if key not in self.subdir_cache:
            self.subdir_cache[key] = list_subdirs(path, self.show_hidden)
        return self.subdir_cache[key]

    def _invalidate_caches(self):
        self.subdir_cache.clear()
        self.drives = get_drives()

    def _append_dir_children(self, path: str, depth: int, parent_key: str):
        if depth > 7:
            return
        subs = self._get_subdirs_cached(path)
        for name in subs:
            full = os.path.join(path, name)
            is_exp = full in self.tree_expanded
            has_kids = has_any_subdir(full, self.show_hidden)
            self.tree_nodes.append({
                "key": full,
                "parent": parent_key,
                "label": name,
                "path": full,
                "depth": depth,
                "kind": "folder",
                "expandable": has_kids,
                "expanded": is_exp,
            })
            if is_exp and has_kids:
                self._append_dir_children(full, depth + 1, full)

    def _rebuild_tree(self, keep_key: str = None):
        if keep_key is None and 0 <= self.tree_sel < len(self.tree_nodes):
            keep_key = self.tree_nodes[self.tree_sel]["key"]

        self.tree_nodes = []

        # 1. Quick Access Section
        qa_exp = "__qa__" in self.tree_expanded
        self.tree_nodes.append({
            "key": "__qa__",
            "parent": None,
            "label": "Quick Access",
            "path": None,
            "depth": 0,
            "kind": "qa",
            "expandable": True,
            "expanded": qa_exp,
        })
        if qa_exp:
            for lbl, p in self.pinned:
                if os.path.isdir(p):
                    self.tree_nodes.append({
                        "key": f"pin::{p}",
                        "parent": "__qa__",
                        "label": lbl,
                        "path": p,
                        "depth": 1,
                        "kind": "pin",
                        "expandable": False,
                        "expanded": False,
                    })

        # 2. This PC + Real Expandable Drives & Directory Tree
        pc_exp = VIRTUAL_THIS_PC in self.tree_expanded
        self.tree_nodes.append({
            "key": VIRTUAL_THIS_PC,
            "parent": None,
            "label": "This PC",
            "path": VIRTUAL_THIS_PC,
            "depth": 0,
            "kind": "pc",
            "expandable": True,
            "expanded": pc_exp,
        })
        if pc_exp:
            for drv in self.drives:
                dpath = drv["path"]
                d_exp = dpath in self.tree_expanded
                has_kids = has_any_subdir(dpath, self.show_hidden)
                self.tree_nodes.append({
                    "key": dpath,
                    "parent": VIRTUAL_THIS_PC,
                    "label": drv["label"],
                    "path": dpath,
                    "depth": 1,
                    "kind": "drive",
                    "dtype": drv["dtype"],
                    "expandable": has_kids,
                    "expanded": d_exp,
                })
                if d_exp and has_kids:
                    self._append_dir_children(dpath, 2, dpath)

        # Restore cursor to keep_key
        if keep_key:
            for i, nd in enumerate(self.tree_nodes):
                if nd["key"] == keep_key:
                    self.tree_sel = i
                    break
        self.tree_sel = max(0, min(self.tree_sel, max(0, len(self.tree_nodes) - 1)))
        self._ensure_tree_visible()

    def _sync_tree_to_path(self, target_path: str):
        """Expand ancestor folders in the Left Tree so target_path is highlighted."""
        if target_path == VIRTUAL_THIS_PC:
            self.tree_expanded.add(VIRTUAL_THIS_PC)
            self._rebuild_tree(keep_key=VIRTUAL_THIS_PC)
            return

        self.tree_expanded.add(VIRTUAL_THIS_PC)
        # Find longest matching drive mount root
        best_root = "/"
        for drv in self.drives:
            dp = drv["path"]
            if target_path == dp or target_path.startswith(dp.rstrip("/") + "/"):
                if len(dp) > len(best_root):
                    best_root = dp

        cur = best_root
        self.tree_expanded.add(cur)
        rel = os.path.relpath(target_path, best_root)
        if rel != ".":
            parts = rel.split(os.sep)
            for part in parts[:-1]:
                cur = os.path.join(cur, part)
                self.tree_expanded.add(cur)

        self._rebuild_tree(keep_key=target_path)

    def _ensure_tree_visible(self):
        vis = (self.STATUS_Y - self.TOP_Y - 6) // 24
        n = len(self.tree_nodes)
        if n == 0:
            self.tree_sel = self.tree_scroll = 0
            return
        self.tree_sel = max(0, min(self.tree_sel, n - 1))
        if self.tree_sel < self.tree_scroll:
            self.tree_scroll = self.tree_sel
        elif self.tree_sel >= self.tree_scroll + vis:
            self.tree_scroll = self.tree_sel - vis + 1
        self.tree_scroll = max(0, min(self.tree_scroll, max(0, n - vis)))

    # -----------------------------------------------------------------------
    # Right Panel Directory Loading & Sorting
    # -----------------------------------------------------------------------
    def _load_directory(self, path: str, push_history: bool = True, sync_tree: bool = True, keep_sel_name: str = None):
        if path != VIRTUAL_THIS_PC and not os.path.isdir(path):
            self.show_toast(f"Folder not accessible: {path}", 2.0)
            return

        if push_history and (not self.history or self.history[self.hist_idx] != path):
            self.history = self.history[:self.hist_idx + 1]
            self.history.append(path)
            if len(self.history) > 80:
                self.history.pop(0)
            self.hist_idx = len(self.history) - 1

        self.current_path = path
        self.selected_paths.clear()
        self.search_filter = ""

        if path == VIRTUAL_THIS_PC:
            self.drives = get_drives()
            self.entries = []
            for d in self.drives:
                self.entries.append({
                    "name": d["label"],
                    "path": d["path"],
                    "is_dir": True,
                    "kind": "drive",
                    "dtype": d["dtype"],
                    "type_label": "Drive",
                    "size": d["total"],
                    "total": d["total"],
                    "used": d["used"],
                    "free": d["free"],
                    "mtime": 0,
                })
        else:
            raw_entries = []
            try:
                with os.scandir(path) as it:
                    for e in it:
                        if not self.show_hidden and e.name.startswith("."):
                            continue
                        try:
                            st = e.stat(follow_symlinks=False)
                            is_d = stat.S_ISDIR(st.st_mode)
                            kind, tlbl = classify_file(e.name, is_d)
                            raw_entries.append({
                                "name": e.name,
                                "path": e.path,
                                "is_dir": is_d,
                                "kind": kind,
                                "type_label": tlbl,
                                "size": 0 if is_d else st.st_size,
                                "mtime": st.st_mtime,
                            })
                        except OSError:
                            pass
            except PermissionError:
                self.show_toast("Permission denied", 2.0)
            except OSError as exc:
                self.show_toast(f"Error: {exc}", 2.0)
            self.entries = self._sort_entries(raw_entries)

        self.file_sel = 0
        self.file_scroll = 0
        if keep_sel_name:
            for i, ent in enumerate(self.entries):
                if ent["name"] == keep_sel_name:
                    self.file_sel = i
                    break
        self._ensure_file_visible()
        if sync_tree:
            self._sync_tree_to_path(path)

    def _sort_entries(self, items: list[dict]) -> list[dict]:
        mode = SORT_MODES[self.sort_idx][0]
        dirs = [x for x in items if x["is_dir"]]
        files = [x for x in items if not x["is_dir"]]

        if mode == "size":
            key_fn = lambda x: (x["size"], x["name"].lower())
        elif mode == "date":
            key_fn = lambda x: (x["mtime"], x["name"].lower())
        elif mode == "type":
            key_fn = lambda x: (x["type_label"].lower(), x["name"].lower())
        else:
            key_fn = lambda x: x["name"].lower()

        dirs.sort(key=key_fn, reverse=self.sort_desc)
        files.sort(key=key_fn, reverse=self.sort_desc)
        return dirs + files

    def _visible_entries(self) -> list[dict]:
        if not self.search_filter:
            return self.entries
        q = self.search_filter.lower()
        return [e for e in self.entries if q in e["name"].lower()]

    def _file_view_metrics(self) -> tuple[int, int]:
        """Returns (cols, visible_rows)."""
        if self.current_path == VIRTUAL_THIS_PC:
            return (1, 5)
        v = VIEW_MODES[self.view_idx][0]
        if v == "grid":
            return (4, 4)
        if v == "compact":
            return (1, 14)
        return (1, 11)

    def _ensure_file_visible(self):
        items = self._visible_entries()
        n = len(items)
        if n == 0:
            self.file_sel = self.file_scroll = 0
            return
        self.file_sel = max(0, min(self.file_sel, n - 1))
        cols, vis_rows = self._file_view_metrics()
        cur_row = self.file_sel // cols
        tot_rows = (n + cols - 1) // cols
        if cur_row < self.file_scroll:
            self.file_scroll = cur_row
        elif cur_row >= self.file_scroll + vis_rows:
            self.file_scroll = cur_row - vis_rows + 1
        self.file_scroll = max(0, min(self.file_scroll, max(0, tot_rows - vis_rows)))

    def navigate_back(self):
        if self.hist_idx > 0:
            self.hist_idx -= 1
            self._load_directory(self.history[self.hist_idx], push_history=False, sync_tree=True)

    def navigate_forward(self):
        if self.hist_idx < len(self.history) - 1:
            self.hist_idx += 1
            self._load_directory(self.history[self.hist_idx], push_history=False, sync_tree=True)

    def navigate_up(self):
        if self.current_path == VIRTUAL_THIS_PC:
            return
        if self.current_path == "/":
            self._load_directory(VIRTUAL_THIS_PC, push_history=True, sync_tree=True)
            return
        parent = os.path.dirname(self.current_path.rstrip("/")) or "/"
        prev_name = os.path.basename(self.current_path.rstrip("/"))
        self._load_directory(parent, push_history=True, sync_tree=True, keep_sel_name=prev_name)

    # -----------------------------------------------------------------------
    # File Operations (Copy, Cut, Paste, Rename, Delete, New Folder, Zip)
    # -----------------------------------------------------------------------
    def _target_paths(self) -> list[str]:
        if self.selected_paths:
            return sorted(self.selected_paths)
        items = self._visible_entries()
        if 0 <= self.file_sel < len(items):
            return [items[self.file_sel]["path"]]
        return []

    def _run_async_op(self, title: str, total: int, worker_fn):
        with self.op_lock:
            self.op_active = True
            self.op_title = title
            self.op_detail = "Preparing..."
            self.op_done = 0
            self.op_total = max(1, total)
        self.modal = "progress"

        def _wrap():
            err = ""
            try:
                worker_fn()
            except Exception as exc:
                err = str(exc)
            with self.op_lock:
                self.op_active = False
            self._pending_refresh = True
            if err:
                self.show_toast(f"Error: {err[:45]}", 3.0)
            else:
                self.show_toast(f"{title} complete", 1.8)

        threading.Thread(target=_wrap, daemon=True).start()

    def _op_set_progress(self, done: int, detail: str):
        with self.op_lock:
            self.op_done = done
            self.op_detail = detail

    def do_paste(self):
        if not self.clipboard or self.current_path == VIRTUAL_THIS_PC:
            return
        mode = self.clipboard["mode"]
        paths = [p for p in self.clipboard["paths"] if os.path.exists(p)]
        if not paths:
            self.show_toast("Clipboard items no longer exist", 1.8)
            return
        self.do_transfer_to(paths, self.current_path, mode=("move" if mode == "cut" else "copy"), clear_clip=(mode == "cut"))

    def do_transfer_to(self, paths: list[str], dest_dir: str, mode: str = "copy", clear_clip: bool = False):
        """Copy or Move one or more files/folders into dest_dir with async progress."""
        if not paths or not dest_dir or dest_dir == VIRTUAL_THIS_PC or not os.path.isdir(dest_dir):
            return
        dest_real = os.path.realpath(dest_dir)
        valid_srcs = []
        for src in paths:
            if not os.path.exists(src):
                continue
            src_real = os.path.realpath(src)
            if os.path.isdir(src_real):
                try:
                    if os.path.commonpath([src_real, dest_real]) == src_real:
                        continue  # Cannot copy/move a folder into itself or a descendant
                except ValueError:
                    pass
            if mode == "move" and os.path.dirname(src_real.rstrip("/")) == dest_real:
                continue
            valid_srcs.append(src)
        if not valid_srcs:
            self.show_toast("Cannot drop folder into itself", 1.8)
            return

        dest_name = os.path.basename(dest_dir.rstrip("/")) or "/"
        verb = "Moving" if mode == "move" else "Copying"

        def _work():
            for i, src in enumerate(valid_srcs):
                name = os.path.basename(src.rstrip("/"))
                dst = unique_dest_path(dest_dir, name)
                self._op_set_progress(i, f"{verb} {name} -> {dest_name}")
                if os.path.abspath(src) == os.path.abspath(dst):
                    continue
                if mode == "move":
                    shutil.move(src, dst)
                elif os.path.isdir(src) and not os.path.islink(src):
                    shutil.copytree(src, dst, symlinks=True)
                else:
                    shutil.copy2(src, dst)
                self._op_set_progress(i + 1, name)
            if clear_clip:
                self.clipboard = None
            self.selected_paths.clear()

        self._run_async_op(f"{verb} to {dest_name}", len(valid_srcs), _work)

    def do_delete(self, paths: list[str]):
        def _work():
            for i, p in enumerate(paths):
                name = os.path.basename(p.rstrip("/"))
                self._op_set_progress(i, f"Deleting {name}...")
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                elif os.path.exists(p) or os.path.islink(p):
                    os.unlink(p)
                self._op_set_progress(i + 1, name)
        self._run_async_op("Deleting", len(paths), _work)

    def do_extract(self, arc_path: str, into_subfolder: bool = True):
        dest_dir = self.current_path
        base = os.path.splitext(os.path.basename(arc_path))[0]
        if base.endswith(".tar"):
            base = base[:-4]
        out_folder = unique_dest_path(dest_dir, base) if into_subfolder else dest_dir

        def _work():
            os.makedirs(out_folder, exist_ok=True)
            self._op_set_progress(0, f"Extracting {os.path.basename(arc_path)}...")
            low = arc_path.lower()
            if low.endswith(".zip"):
                if shutil.which("unzip"):
                    subprocess.run(["unzip", "-o", arc_path, "-d", out_folder], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.run(["7z", "x", "-y", f"-o{out_folder}", arc_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif low.endswith(".7z"):
                subprocess.run(["7z", "x", "-y", f"-o{out_folder}", arc_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif low.endswith(".rar"):
                if shutil.which("unrar"):
                    subprocess.run(["unrar", "x", "-o+", "-y", arc_path, out_folder.rstrip("/") + "/"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.run(["7z", "x", "-y", f"-o{out_folder}", arc_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.run(["tar", "-xf", arc_path, "-C", out_folder], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._op_set_progress(1, "Done")

        self._run_async_op("Extracting Archive", 1, _work)

    def do_compress_zip(self, paths: list[str]):
        dest_dir = self.current_path
        first = os.path.basename(paths[0].rstrip("/"))
        zip_name = (os.path.splitext(first)[0] if len(paths) == 1 else "archive") + ".zip"
        out_zip = unique_dest_path(dest_dir, zip_name)

        def _work():
            self._op_set_progress(0, f"Creating {os.path.basename(out_zip)}...")
            rel_names = [os.path.basename(p.rstrip("/")) for p in paths]
            if shutil.which("zip"):
                subprocess.run(["zip", "-r", "-q", out_zip] + rel_names, cwd=dest_dir, check=True)
            else:
                subprocess.run(["7z", "a", "-tzip", "-y", out_zip] + rel_names, cwd=dest_dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._op_set_progress(1, os.path.basename(out_zip))

        self._run_async_op("Creating ZIP", 1, _work)

    def do_compress_7z(self, paths: list[str]):
        dest_dir = self.current_path
        first = os.path.basename(paths[0].rstrip("/"))
        arc_name = (os.path.splitext(first)[0] if len(paths) == 1 else "archive") + ".7z"
        out_7z = unique_dest_path(dest_dir, arc_name)

        def _work():
            self._op_set_progress(0, f"Creating {os.path.basename(out_7z)}...")
            rel_names = [os.path.basename(p.rstrip("/")) for p in paths]
            subprocess.run(
                ["7z", "a", "-t7z", "-mx=5", "-y", out_7z] + rel_names,
                cwd=dest_dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self._op_set_progress(1, os.path.basename(out_7z))

        self._run_async_op("Creating 7Z", 1, _work)

    # -----------------------------------------------------------------------
    # Built-In Viewers (Text/Code, Image, Audio, Properties)
    # -----------------------------------------------------------------------
    def stop_audio_preview(self):
        if self.audio_proc:
            try:
                self.audio_proc.terminate()
                self.audio_proc.wait(timeout=1.0)
            except Exception:
                try:
                    self.audio_proc.kill()
                except Exception:
                    pass
            self.audio_proc = None
            self.audio_name = ""

    def play_audio_preview(self, path: str):
        self.stop_audio_preview()
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        try:
            self.audio_proc = subprocess.Popen(
                ["mpv", "--no-video", "--ao=alsa", "--really-quiet", "--no-terminal", path],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.audio_name = os.path.basename(path)
            self.show_toast(f"Playing: {self.audio_name} (SEL/Tools to Stop)", 2.2)
        except Exception as exc:
            self.show_toast(f"Audio error: {exc}", 2.0)


    def open_properties(self, ent: dict):
        p = ent["path"]
        lines = [
            ("Name", ent["name"]),
            ("Type", ent["type_label"]),
            ("Location", os.path.dirname(p) or "/"),
        ]
        if ent["kind"] == "drive":
            lines.append(("Capacity", fmt_size(ent["size"])))
            lines.append(("Used Space", fmt_size(ent["used"])))
            lines.append(("Free Space", fmt_size(ent["free"])))
        else:
            try:
                st = os.lstat(p)
                if ent["is_dir"]:
                    cnt_f, cnt_d, tot_b = 0, 0, 0
                    for root, dirs, files in os.walk(p):
                        cnt_d += len(dirs)
                        cnt_f += len(files)
                        for fn in files:
                            try:
                                tot_b += os.path.getsize(os.path.join(root, fn))
                            except OSError:
                                pass
                        if cnt_f + cnt_d > 5000:
                            break
                    lines.append(("Contains", f"{cnt_f} files, {cnt_d} folders"))
                    lines.append(("Total Size", fmt_size(tot_b)))
                else:
                    lines.append(("Size", f"{fmt_size(st.st_size)} ({st.st_size:,} bytes)"))
                lines.append(("Permissions", stat.filemode(st.st_mode)))
                dt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                lines.append(("Modified", dt))
            except OSError as exc:
                lines.append(("Error", str(exc)))
        self.prop_lines = lines
        self.modal = "properties"

    def open_entry(self, ent: dict):
        if ent["is_dir"]:
            self._load_directory(ent["path"], push_history=True, sync_tree=True)
            return
        k = ent["kind"]
        if k == "image":
            self.open_image_viewer(ent["path"])
        elif k == "audio":
            self.play_audio_preview(ent["path"])
        elif k in ("text", "python", "script", "json"):
            self.open_text_viewer(ent["path"])
        elif k == "archive":
            self.open_confirm(
                "Extract Archive?",
                [f"Extract {ent['name']}", f"into {self.current_path}?"],
                lambda: self.do_extract(ent["path"]),
            )
        else:
            # Offer text viewer for small unknown files (< 128 KB)
            if ent["size"] <= 128 * 1024:
                self.open_text_viewer(ent["path"])
            else:
                self.open_properties(ent)

    # -----------------------------------------------------------------------
    # Context / Command Menu & Dialog Launchers
    # -----------------------------------------------------------------------
