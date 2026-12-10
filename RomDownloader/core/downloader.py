#!/usr/bin/env python3
"""Async Streaming HTTP ROM Downloader with Live Progress, Speed & Auto-Extraction."""

import os
import threading
import time
import urllib.request

from core.extractor import extract_archive
from core.models import (
    DownloadRecord,
    KEEP_ZIP_SYSTEMS,
    RomEntry,
    fmt_bytes,
    is_archive_path,
    resolve_dest_folder,
    sanitize_filename,
)

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
}


class RomDownloadManager:
    """Single-responsibility background downloader + archive extractor with thread-safe telemetry."""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = False
        self.cancel_req = False
        self.stage = "Idle"           # "Idle" | "Downloading" | "Extracting" | "Done" | "Error"
        self.status_text = "Ready to browse & download ROMs"
        self.active_title = ""
        self.bytes_done = 0
        self.bytes_total = 0
        self.speed_bps = 0.0
        self.history: list[DownloadRecord] = []

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "busy": self.busy,
                "stage": self.stage,
                "status_text": self.status_text,
                "active_title": self.active_title,
                "bytes_done": self.bytes_done,
                "bytes_total": self.bytes_total,
                "speed_bps": self.speed_bps,
                "history": list(self.history),
            }

    def cancel(self):
        self.cancel_req = True

    def download_async(
        self,
        entry: RomEntry,
        provider,
        auto_extract: bool = True,
        delete_archive: bool = True,
        on_done=None,
    ):
        if self.busy:
            return
        self.cancel_req = False
        self.busy = True
        with self.lock:
            self.stage = "Downloading"
            self.active_title = entry.title
            self.bytes_done = 0
            self.bytes_total = entry.size_bytes
            self.speed_bps = 0.0
            self.status_text = f"Resolving {entry.title}..."

        def _worker():
            ok = False
            final_msg = ""
            rec = None
            tmp_path = ""
            try:
                dl_url, extra_hdrs = provider.resolve_download(entry)
                if not dl_url:
                    raise RuntimeError("No downloadable URL resolved")

                dest_dir = resolve_dest_folder(entry.console)
                os.makedirs(dest_dir, exist_ok=True)
                fname = sanitize_filename(entry.filename)
                dest_path = os.path.join(dest_dir, fname)
                tmp_path = dest_path + ".part"

                hdrs = dict(HTTP_HEADERS)
                if extra_hdrs:
                    hdrs.update(extra_hdrs)
                req = urllib.request.Request(dl_url, headers=hdrs)

                with self.lock:
                    self.status_text = f"Downloading {fname}..."

                t0 = time.monotonic()
                done = 0
                with urllib.request.urlopen(req, timeout=25) as resp:
                    cl = resp.headers.get("Content-Length")
                    tot = int(cl) if (cl and cl.isdigit()) else entry.size_bytes
                    with self.lock:
                        self.bytes_total = tot
                    with open(tmp_path, "wb") as out_f:
                        while True:
                            if self.cancel_req:
                                raise RuntimeError("Cancelled by user")
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            done += len(chunk)
                            el = max(0.05, time.monotonic() - t0)
                            with self.lock:
                                self.bytes_done = done
                                self.speed_bps = done / el

                os.replace(tmp_path, dest_path)
                tmp_path = ""

                rec = DownloadRecord(
                    title=entry.title,
                    console=os.path.basename(dest_dir),
                    local_path=dest_path,
                    extracted=False,
                    status=f"Saved ({fmt_bytes(done)})",
                )

                # Auto-extract compressed archives (.zip / .7z / .rar / .tar.*)
                should_extract = auto_extract and is_archive_path(dest_path)
                # Keep .zip intact for Arcade/NeoGeo emulators unless it's .7z/.rar!
                if should_extract and dest_path.lower().endswith(".zip") and entry.console.upper() in KEEP_ZIP_SYSTEMS:
                    should_extract = False
                    rec.status = f"Saved Arcade ZIP ({fmt_bytes(done)})"

                if should_extract:
                    with self.lock:
                        self.stage = "Extracting"
                        self.status_text = f"Extracting {fname}..."
                    ex_ok, ex_msg, new_files = extract_archive(
                        dest_path, dest_dir=dest_dir, delete_archive=delete_archive,
                    )
                    if ex_ok:
                        rec.extracted = True
                        rec.extracted_files = new_files
                        rec.status = ex_msg
                        final_msg = f"Downloaded & {ex_msg} -> {os.path.basename(dest_dir)}/"
                    else:
                        rec.status = f"Saved (extract err: {ex_msg})"
                        final_msg = f"Downloaded, but {ex_msg}"
                else:
                    final_msg = f"Saved to {os.path.basename(dest_dir)}/{fname}"

                with self.lock:
                    self.history.insert(0, rec)
                    del self.history[40:]
                    self.stage = "Done"
                    self.status_text = final_msg
                ok = True
            except Exception as exc:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                final_msg = str(exc)
                with self.lock:
                    self.stage = "Error"
                    self.status_text = f"Failed: {final_msg[:90]}"
            finally:
                with self.lock:
                    self.busy = False
                if on_done:
                    on_done(ok, final_msg, rec)

        threading.Thread(target=_worker, daemon=True).start()

    def extract_existing_async(self, rec: DownloadRecord, delete_archive: bool = False, on_done=None):
        if self.busy or not rec or not os.path.isfile(rec.local_path):
            return
        self.busy = True
        with self.lock:
            self.stage = "Extracting"
            self.active_title = rec.title
            self.status_text = f"Extracting {os.path.basename(rec.local_path)}..."

        def _worker():
            ok = False
            msg = ""
            try:
                ok, msg, new_files = extract_archive(rec.local_path, delete_archive=delete_archive)
                with self.lock:
                    if ok:
                        rec.extracted = True
                        rec.extracted_files = new_files
                        rec.status = msg
                        self.stage = "Done"
                        self.status_text = f"{rec.title}: {msg}"
                    else:
                        self.stage = "Error"
                        self.status_text = msg
            finally:
                with self.lock:
                    self.busy = False
                if on_done:
                    on_done(ok, msg, rec)

        threading.Thread(target=_worker, daemon=True).start()
