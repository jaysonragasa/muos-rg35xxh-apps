#!/usr/bin/env python3
"""Unified Archive Extractor for .zip, .7z, .rar, .tar.* on Anbernic muOS."""

import os
import shutil
import subprocess

from core.models import is_archive_path


def _list_snapshot(directory: str) -> set[str]:
    try:
        return set(os.listdir(directory))
    except OSError:
        return set()


def extract_archive(
    arc_path: str,
    dest_dir: str | None = None,
    delete_archive: bool = False,
) -> tuple[bool, str, list[str]]:
    """Extract .zip / .7z / .rar / .tar.* into dest_dir using native ARM64 CLI tools.

    Returns (ok, message, newly_created_filenames).
    """
    if not arc_path or not os.path.isfile(arc_path):
        return False, "Archive file not found", []
    if not is_archive_path(arc_path):
        return False, "File is not a supported archive", []

    target_dir = dest_dir or os.path.dirname(arc_path)
    os.makedirs(target_dir, exist_ok=True)
    before = _list_snapshot(target_dir)
    low = arc_path.lower()

    try:
        if low.endswith(".zip"):
            if shutil.which("unzip"):
                cmd = ["unzip", "-o", arc_path, "-d", target_dir]
            elif shutil.which("7z"):
                cmd = ["7z", "x", "-y", f"-o{target_dir}", arc_path]
            else:
                return False, "No unzip or 7z binary installed", []
        elif low.endswith(".7z"):
            if shutil.which("7z"):
                cmd = ["7z", "x", "-y", f"-o{target_dir}", arc_path]
            elif shutil.which("7zr"):
                cmd = ["7zr", "x", "-y", f"-o{target_dir}", arc_path]
            else:
                return False, "7z not installed", []
        elif low.endswith(".rar"):
            if shutil.which("unrar"):
                cmd = ["unrar", "x", "-o+", "-y", arc_path, target_dir.rstrip("/") + "/"]
            elif shutil.which("7z"):
                cmd = ["7z", "x", "-y", f"-o{target_dir}", arc_path]
            else:
                return False, "unrar / 7z not installed", []
        else:
            cmd = ["tar", "-xf", arc_path, "-C", target_dir]

        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if proc.returncode != 0:
            err_txt = (proc.stderr or proc.stdout).decode("utf-8", "ignore").strip().splitlines()
            tail = err_txt[-1][:80] if err_txt else f"exit code {proc.returncode}"
            return False, f"Extract failed: {tail}", []

        after = _list_snapshot(target_dir)
        new_files = sorted(after - before)

        if delete_archive:
            try:
                os.remove(arc_path)
            except OSError:
                pass

        cnt = len(new_files)
        msg = f"Extracted {cnt} item(s)" if cnt else "Extracted (overwrote existing)"
        return True, msg, new_files
    except subprocess.TimeoutExpired:
        return False, "Extraction timed out", []
    except Exception as exc:
        return False, f"Extract error: {exc}", []
