#!/usr/bin/env python3
"""GGUF Model Catalog, Local SD Scanner & Resumable Async Model / Engine Downloader."""

import io
import lzma
import os
import re
import tarfile
import threading
import time
import urllib.request

from ai_core.constants import (
    BIN_DIR,
    LLAMA_RELEASE_URL,
    LLAMA_SERVER_BIN,
    MODEL_CATALOG,
    MODELS_DIR,
    SD_MODELS_DIR,
)


class ModelManager:
    """Manages local GGUF models, llama-server binary detection, and async downloads."""

    def __init__(self):
        self.lock = threading.Lock()
        self.downloading = False
        self.dl_label = ""
        self.dl_done_bytes = 0
        self.dl_total_bytes = 0
        self.dl_speed_mbps = 0.0
        self.dl_error = ""
        self.dl_finished_id = ""
        self._cancel = False

        os.makedirs(MODELS_DIR, exist_ok=True)
        os.makedirs(BIN_DIR, exist_ok=True)

    def has_engine(self) -> bool:
        return os.path.isfile(LLAMA_SERVER_BIN) and os.access(LLAMA_SERVER_BIN, os.X_OK)

    def find_local_path(self, filename: str) -> str | None:
        for d in (MODELS_DIR, SD_MODELS_DIR):
            p = os.path.join(d, filename)
            if os.path.isfile(p) and os.path.getsize(p) > 5_000_000:
                return p
        return None

    def list_models(self) -> list[dict]:
        """Return curated catalog entries enriched with local status + any extra user .gguf files."""
        items = []
        known_files = set()
        for m in MODEL_CATALOG:
            ent = dict(m)
            lp = self.find_local_path(m["filename"])
            ent["local_path"] = lp
            ent["installed"] = lp is not None
            if lp:
                ent["actual_mb"] = round(os.path.getsize(lp) / 1048576.0, 1)
            known_files.add(m["filename"].lower())
            items.append(ent)

        # Also auto-discover any custom .gguf files user dropped into models/ or /mnt/mmc/MODELS/
        for d in (MODELS_DIR, SD_MODELS_DIR):
            if not os.path.isdir(d):
                continue
            for fn in sorted(os.listdir(d)):
                if not fn.lower().endswith(".gguf") or fn.lower() in known_files:
                    continue
                fp = os.path.join(d, fn)
                if not os.path.isfile(fp) or os.path.getsize(fp) < 5_000_000:
                    continue
                known_files.add(fn.lower())
                sz_mb = round(os.path.getsize(fp) / 1048576.0, 1)
                items.append({
                    "id": f"custom::{fn}",
                    "name": os.path.splitext(fn)[0][:32],
                    "quant": "GGUF",
                    "size_mb": int(sz_mb),
                    "actual_mb": sz_mb,
                    "ram_note": f"Custom ({sz_mb:.0f} MB)",
                    "desc": f"Local GGUF in {d}",
                    "filename": fn,
                    "url": "",
                    "ctx": 768,
                    "local_path": fp,
                    "installed": True,
                })
        return items

    def delete_model(self, item: dict) -> bool:
        lp = item.get("local_path")
        if lp and os.path.isfile(lp):
            try:
                os.remove(lp)
                return True
            except OSError:
                return False
        return False

    def cancel_download(self):
        self._cancel = True

    def download_snapshot(self) -> dict:
        with self.lock:
            pct = 0.0
            if self.dl_total_bytes > 0:
                pct = min(100.0, (self.dl_done_bytes / self.dl_total_bytes) * 100.0)
            return {
                "active": self.downloading,
                "label": self.dl_label,
                "done_mb": self.dl_done_bytes / 1048576.0,
                "total_mb": self.dl_total_bytes / 1048576.0,
                "pct": pct,
                "speed": self.dl_speed_mbps,
                "error": self.dl_error,
                "finished_id": self.dl_finished_id,
            }

    def clear_finished(self):
        with self.lock:
            self.dl_finished_id = ""
            self.dl_error = ""

    def start_model_download(self, item: dict):
        with self.lock:
            if self.downloading:
                return
            self.downloading = True
            self._cancel = False
            self.dl_label = item["name"]
            self.dl_done_bytes = 0
            self.dl_total_bytes = int(item.get("size_mb", 0)) * 1048576
            self.dl_speed_mbps = 0.0
            self.dl_error = ""
            self.dl_finished_id = ""

        def _worker():
            dest = os.path.join(MODELS_DIR, item["filename"])
            part = dest + ".part"
            try:
                os.makedirs(MODELS_DIR, exist_ok=True)
                existing = os.path.getsize(part) if os.path.isfile(part) else 0
                headers = {"User-Agent": "Mozilla/5.0 (Linux; aarch64) PocketAI/1.0"}
                if existing > 0:
                    headers["Range"] = f"bytes={existing}-"
                req = urllib.request.Request(item["url"], headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    status = getattr(resp, "status", 200)
                    mode = "ab" if (existing > 0 and status == 206) else "wb"
                    if mode == "wb":
                        existing = 0
                    cl = int(resp.headers.get("Content-Length", "0") or "0")
                    total = (existing + cl) if cl > 0 else self.dl_total_bytes
                    with self.lock:
                        self.dl_done_bytes = existing
                        self.dl_total_bytes = total

                    t_start = time.time()
                    session_bytes = 0
                    with open(part, mode) as out:
                        while not self._cancel:
                            chunk = resp.read(131072)
                            if not chunk:
                                break
                            out.write(chunk)
                            session_bytes += len(chunk)
                            dt = max(0.1, time.time() - t_start)
                            with self.lock:
                                self.dl_done_bytes = existing + session_bytes
                                self.dl_speed_mbps = (session_bytes / 1048576.0) / dt

                if self._cancel:
                    with self.lock:
                        self.dl_error = "Download paused (resumable)"
                else:
                    os.replace(part, dest)
                    with self.lock:
                        self.dl_finished_id = item["id"]
            except Exception as exc:
                with self.lock:
                    self.dl_error = str(exc)[:72]
            finally:
                with self.lock:
                    self.downloading = False

        threading.Thread(target=_worker, daemon=True).start()

    def start_engine_download(self):
        """Download & extract official ARM64 llama-server + runtime .so libs into bin/."""
        with self.lock:
            if self.downloading:
                return
            self.downloading = True
            self._cancel = False
            self.dl_label = "llama.cpp ARM64 Engine"
            self.dl_done_bytes = 0
            self.dl_total_bytes = 20 * 1048576
            self.dl_speed_mbps = 0.0
            self.dl_error = ""
            self.dl_finished_id = ""

        def _worker():
            tgz = os.path.join(BIN_DIR, "llama-arm64.tar.gz.part")
            try:
                os.makedirs(BIN_DIR, exist_ok=True)
                req = urllib.request.Request(LLAMA_RELEASE_URL, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    cl = int(resp.headers.get("Content-Length", "0") or "0")
                    if cl > 0:
                        with self.lock:
                            self.dl_total_bytes = cl
                    t0 = time.time()
                    got = 0
                    with open(tgz, "wb") as f:
                        while not self._cancel:
                            blk = resp.read(131072)
                            if not blk:
                                break
                            f.write(blk)
                            got += len(blk)
                            with self.lock:
                                self.dl_done_bytes = got
                                self.dl_speed_mbps = (got / 1048576.0) / max(0.1, time.time() - t0)

                if self._cancel:
                    try:
                        os.remove(tgz)
                    except OSError:
                        pass
                    return

                with self.lock:
                    self.dl_label = "Extracting ARM64 Engine..."

                # ExFAT-safe extraction: write real .so directly under exact DT_NEEDED SONAME (zero symlinks!)
                soname_map = {
                    "llama-server": "llama-server",
                    "libllama-server-impl.so": "libllama-server-impl.so",
                    "libllama-common.so.1.2.0": "libllama-common.so.1",
                    "libllama.so.1.2.0": "libllama.so.1",
                    "libmtmd.so.1.2.0": "libmtmd.so.1",
                    "libggml.so.1.3.0": "libggml.so.1",
                    "libggml-base.so.1.3.0": "libggml-base.so.1",
                    "libggml-cpu-armv8.0_1.so": "libggml-cpu-armv8.0_1.so",
                }
                with tarfile.open(tgz, "r:gz") as tf:
                    for m in tf.getmembers():
                        if not m.isfile():
                            continue
                        bn = os.path.basename(m.name)
                        out_name = soname_map.get(bn)
                        if not out_name:
                            # Forward-compatible fallback if future llama.cpp bumps patch version
                            if bn.startswith("libllama-common.so.") and bn.count(".") >= 3:
                                out_name = "libllama-common.so.1"
                            elif bn.startswith("libllama.so.") and bn.count(".") >= 3:
                                out_name = "libllama.so.1"
                            elif bn.startswith("libmtmd.so.") and bn.count(".") >= 3:
                                out_name = "libmtmd.so.1"
                            elif bn.startswith("libggml-base.so.") and bn.count(".") >= 3:
                                out_name = "libggml-base.so.1"
                            elif bn.startswith("libggml.so.") and bn.count(".") >= 3:
                                out_name = "libggml.so.1"
                            elif bn.startswith("libggml-cpu-armv8.0"):
                                out_name = bn
                        if not out_name:
                            continue
                        src_f = tf.extractfile(m)
                        if src_f:
                            dst = os.path.join(BIN_DIR, out_name)
                            with open(dst, "wb") as out:
                                out.write(src_f.read())
                            os.chmod(dst, 0o755)
                try:
                    os.remove(tgz)
                except OSError:
                    pass

                # Also bundle Debian gcc-14 libstdc++.so.6 (622 KB) into bin/ for CXXABI_1.3.15 on muOS!
                with self.lock:
                    self.dl_label = "Installing libstdc++6 (ARM64)..."
                self._install_libstdcxx()

                with self.lock:
                    self.dl_finished_id = "__engine__"
            except Exception as exc:
                with self.lock:
                    self.dl_error = str(exc)[:72]
            finally:
                with self.lock:
                    self.downloading = False

        threading.Thread(target=_worker, daemon=True).start()

    def _install_libstdcxx(self):
        """Fetch Debian ARM64 gcc-14 libstdc++.so.6 (GLIBC<=2.38, CXXABI_1.3.15) into bin/."""
        out_so = os.path.join(BIN_DIR, "libstdc++.so.6")
        if os.path.isfile(out_so) and os.path.getsize(out_so) > 1_500_000:
            return
        pool_url = "https://deb.debian.org/debian/pool/main/g/gcc-14/"
        req = urllib.request.Request(pool_url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        debs = sorted(set(re.findall(r'libstdc\+\+6_14\.2\.0-[^"]+?_arm64\.deb', html)))
        if not debs:
            debs = sorted(set(re.findall(r'libstdc\+\+6_14\.[^"]+?_arm64\.deb', html)))
        if not debs:
            return
        deb_bytes = urllib.request.urlopen(
            urllib.request.Request(pool_url + debs[-1], headers={"User-Agent": "Mozilla/5.0"}),
            timeout=30,
        ).read()
        pos = 8
        data_tar = None
        while pos + 60 <= len(deb_bytes):
            hdr = deb_bytes[pos : pos + 60]
            nm = hdr[0:16].decode("ascii", "ignore").strip()
            sz = int(hdr[48:58].decode("ascii", "ignore").strip())
            pos += 60
            content = deb_bytes[pos : pos + sz]
            pos += sz + (sz & 1)
            if nm.startswith("data.tar.xz"):
                data_tar = content
                break
        if not data_tar:
            return
        raw_tar = lzma.decompress(data_tar)
        with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:*") as tf:
            for m in tf.getmembers():
                if m.isfile() and "libstdc++.so.6." in m.name:
                    src = tf.extractfile(m)
                    if src:
                        with open(out_so, "wb") as f:
                            f.write(src.read())
                        os.chmod(out_so, 0o755)
                    return
