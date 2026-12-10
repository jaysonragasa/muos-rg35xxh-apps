#!/usr/bin/env python3
"""
File Explorer (Microsoft Windows 11 Style) for Anbernic RG35XX H (muOS 640x480)
Modular SOLID orchestrator delegating to explorer/ package modules:
  - explorer/constants.py  : Palette, layouts, OSK, Help tabs, cursors
  - explorer/sdl_gfx.py    : Optimized SDL2/TTF/IMG/GFX renderer (blend/rect/measure cache)
  - explorer/fs_ops.py     : Folder tree, directory listing, ThumbCache, async file ops
  - explorer/editor_ui.py  : Inline Code Editor & Image Viewer/Editor controllers/views
  - explorer/views.py      : Fluent UI chrome, ribbon, tree, file list/grid, modals, OSK
  - explorer/input_ctrl.py : Gamepad, Mouse + B-Slow, Drag-and-Drop, context menus
"""

import collections
import json
import os
import queue
import signal
import sys
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import image_editor as ie
from explorer.constants import *  # noqa: F401,F403
from explorer.sdl_gfx import ExplorerGfxMixin, sdl, ttf, img
from explorer.fs_ops import (
    FileOpsMixin, ThumbCache, get_default_pins, get_battery_percent, get_drives,
)
from explorer.editor_ui import EditorControllerMixin, ImageEditorControllerMixin
from explorer.views import ExplorerViewsMixin
from explorer.input_ctrl import ExplorerInputMixin


class FileExplorerApp(
    ExplorerGfxMixin,
    FileOpsMixin,
    EditorControllerMixin,
    ImageEditorControllerMixin,
    ExplorerViewsMixin,
    ExplorerInputMixin,
):
    TREE_W = 216
    TOP_Y = 85
    STATUS_Y = 434
    FOOTER_Y = 456

    def __init__(self):
        self.running = True
        self.TREE_W = 216
        self.show_hidden = False
        self.sort_idx = 0
        self.sort_desc = False
        self.view_idx = 0  # 0=details, 1=grid, 2=compact
        self.pinned = get_default_pins()

        self._load_state()

        # Left Panel Folder Tree state
        self.tree_expanded = {
            "__qa__",
            VIRTUAL_THIS_PC,
            "/mnt/mmc",
        }
        self.tree_nodes = []      # flattened visible tree items
        self.tree_sel = 0
        self.tree_scroll = 0
        self.subdir_cache = {}    # path -> (list_of_names, has_sub_dict)

        # Right Panel Navigation & File Listing state
        self.current_path = "/mnt/mmc" if os.path.isdir("/mnt/mmc") else "/"
        self.focus_pane = "tree"  # "tree" | "files"
        self.entries = []         # current folder entries or This PC drives
        self.file_sel = 0
        self.file_scroll = 0
        self.selected_paths = set()
        self.search_filter = ""

        # Back / Forward navigation history
        self.history = [self.current_path]
        self.hist_idx = 0

        # Clipboard: {"mode": "copy"|"cut", "paths": [...]}
        self.clipboard = None

        # Active modal/overlay: None | "menu" | "osk" | "confirm" | "properties" | "text_view" | "img_view" | "progress"
        self.modal = None
        self.menu_idx = 0
        self.menu_items = []

        # Virtual keyboard modal state
        self.osk_title = ""
        self.osk_text = ""
        self.osk_caps = False
        self.osk_sym = False
        self.osk_max_len = 48
        self.osk_return_modal = None
        self.osk_inline = False
        self.osk_h = int(SCREEN_H * 0.40)  # Default 40% (192px), resizable via top splitter gripper
        self.dragging_osk_splitter = False
        self.osk_row = 1
        self.osk_col = 0
        self.osk_callback = None

        # Confirm dialog state
        self.confirm_title = ""
        self.confirm_lines = []
        self.confirm_yes_sel = False
        self.confirm_callback = None
        self.confirm_return_modal = None
        self.menu_return_modal = None

        # Help & Controls Guide modal state
        self.help_tab = 0
        self.help_scroll = 0
        self.help_return_modal = None

        # Properties modal state
        self.prop_lines = []

        # Code & Text Editor state (modal == "text_view")
        self.tv_title = ""
        self.tv_lines = []
        self.tv_scroll = 0
        self.tv_hscroll = 0
        self.ed_path = ""
        self.ed_lang = "text"
        self.ed_dirty = False
        self.ed_cur_line = 0
        self.ed_cur_col = 0
        self.ed_folds = {}
        self.ed_folded = set()
        self.ed_vis_rows = []
        self.ed_tokens = []
        self.ed_undo = []
        self.ed_error_line = -1
        self.ed_error_msg = ""
        self.mono_cw = 7

        # Image Viewer state
        self.iv_paths = []
        self.iv_idx = 0
        self.iv_tex = None
        self.iv_w = 0
        self.iv_h = 0
        self.iv_zoom = 1.0

        # Audio inline preview (mpv)
        self.audio_proc = None
        self.audio_name = ""

        # Async file op progress
        self.op_lock = threading.Lock()
        self.op_active = False
        self.op_title = ""
        self.op_detail = ""
        self.op_done = 0
        self.op_total = 1
        self._pending_refresh = False

        # Telemetry & UI polish
        self.battery_pct = get_battery_percent()
        self.last_sys_poll = 0.0
        self.toast_msg = ""
        self.toast_until = 0.0
        self.exit_confirm_until = 0.0
        self.btn_held = {}
        self.b_used_as_mod = False
        self.dpad_dir = (0, 0)
        self.dpad_next_repeat = 0.0
        self.dpad_repeat_count = 0

        # Mouse & Virtual Stick Cursor state
        self.mouse_x = float(SCREEN_W // 2)
        self.mouse_y = float(SCREEN_H // 2)
        self.mouse_active = False
        self.mouse_visible = False
        self.mouse_slow = False
        self.mouse_last_move = 0.0
        self.last_frame_time = time.time()
        self.rstick_next_scroll = 0.0
        self.dragging_splitter = False
        self.drag_arm = None       # {"paths", "start_x", "start_y", "idx", "ent", "mbtn"}
        self.drag_active = False
        self.drag_paths = []
        self.drag_ask_menu = False
        self.drag_drop_dir = None
        self.drag_drop_label = ""
        self.drag_hover_tree_key = None
        self.drag_hover_since = 0.0
        self.pending_drop = None   # (paths, dest_dir) for A+X Drop Context Menu
        self.last_click_time = 0.0
        self.last_click_key = None
        self.ui_hits = []
        self.cursor_arrow_tex = None
        self.cursor_arrow_sz = (0, 0)
        self.cursor_hres_tex = None
        self.cursor_hres_sz = (0, 0)
        self.cursor_vres_tex = None
        self.cursor_vres_sz = (0, 0)

        # Image Editor state (modal == "img_edit")
        self.img_doc = None
        self.ie_tool = "pencil"   # pencil | crop | resize | bc | pick | pan
        self.ie_aa = True
        self.ie_size = 4
        self.ie_color = ie.PALETTE_COLORS[2]
        self.ie_zoom = 1.0
        self.ie_pan_x = 0.0
        self.ie_pan_y = 0.0
        self.ie_drawing = False
        self.ie_last_pt = None
        self.ie_panning = False
        self.ie_pan_start = None
        self.ie_crop = [0, 0, 0, 0]
        self.ie_cropping = False
        self.ie_crop_anchor = None
        self.ie_bright = 0
        self.ie_contrast = 0
        self.ie_bc_focus = 0  # 0=brightness, 1=contrast (for D-pad)
        self.ie_dragging_slider = None
        self.ie_res_w = 0
        self.ie_res_h = 0
        self.ie_res_lock = True
        self.ie_img_rect = (87, 56, 1, 1)

        self.text_cache = collections.OrderedDict()
        self.max_text_cache = 380

        # Init SDL2
        self._init_sdl()
        self.thumbs = ThumbCache(self.rend)

        # Build initial tree & directory listing
        self.drives = get_drives()
        self._rebuild_tree()
        self._load_directory(self.current_path, push_history=False, sync_tree=True)

    # -----------------------------------------------------------------------
    # Persistence
    # -----------------------------------------------------------------------
    def _load_state(self):
        if not os.path.exists(STATE_PATH):
            return
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                s = json.load(f)
            self.show_hidden = bool(s.get("show_hidden", False))
            self.sort_idx = int(s.get("sort_idx", 0)) % len(SORT_MODES)
            self.sort_desc = bool(s.get("sort_desc", False))
            self.view_idx = int(s.get("view_idx", 0)) % len(VIEW_MODES)
            tw = int(s.get("tree_w", 216))
            self.TREE_W = max(140, min(330, tw))
            oh = int(s.get("osk_h", int(SCREEN_H * 0.40)))
            self.osk_h = max(144, min(360, oh))
            pins = s.get("pinned")
            if isinstance(pins, list) and pins:
                valid = [(lbl, p) for lbl, p in pins if os.path.isdir(p)]
                if valid:
                    self.pinned = valid
        except Exception:
            pass

    def _save_state(self):
        try:
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({
                    "show_hidden": self.show_hidden,
                    "sort_idx": self.sort_idx,
                    "sort_desc": self.sort_desc,
                    "view_idx": self.view_idx,
                    "tree_w": self.TREE_W,
                    "osk_h": self.osk_h,
                    "pinned": self.pinned,
                }, f)
            os.replace(tmp, STATE_PATH)
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # SDL2 Init & Drawing Primitives
    # -----------------------------------------------------------------------

    def update(self):
        now = time.time()
        if self._pending_refresh:
            self._pending_refresh = False
            if self.modal == "progress":
                self.modal = None
            self._invalidate_caches()
            self._rebuild_tree()
            self._load_directory(self.current_path, push_history=False, sync_tree=False)

        if now - self.last_sys_poll > 4.0:
            self.battery_pct = get_battery_percent()
            self.last_sys_poll = now

        if self.audio_proc and self.audio_proc.poll() is not None:
            self.audio_proc = None
            self.audio_name = ""

        self.thumbs.pump(max_per_frame=4)

    # -----------------------------------------------------------------------
    # Windows 11 File Explorer Chrome, Ribbon, Breadcrumb, Split Panes
    # -----------------------------------------------------------------------

    def render(self):
        self.ui_hits = []
        self.fill_rect(0, 0, SCREEN_W, SCREEN_H, C_CHROME)
        self.draw_title_chrome()

        in_editor_bg = (
            self.modal == "text_view"
            or (self.modal == "osk" and self.osk_return_modal == "text_view")
            or (self.modal == "menu" and self.menu_return_modal == "text_view")
            or (self.modal == "confirm" and self.confirm_return_modal == "text_view")
            or (self.modal == "help" and self.help_return_modal == "text_view")
        )
        in_img_edit_bg = (
            self.modal == "img_edit"
            or (self.modal == "osk" and self.osk_return_modal == "img_edit")
            or (self.modal == "menu" and self.menu_return_modal == "img_edit")
            or (self.modal == "confirm" and self.confirm_return_modal == "img_edit")
            or (self.modal == "help" and self.help_return_modal == "img_edit")
        )

        if in_editor_bg:
            self.draw_text_viewer()
            if self.modal == "menu":
                self.draw_menu_modal()
            elif self.modal == "confirm":
                self.draw_confirm_modal()
            elif self.modal == "osk":
                self.draw_osk_modal()
            elif self.modal == "help":
                self.draw_help_modal()
        elif in_img_edit_bg:
            self.draw_image_editor()
            if self.modal == "menu":
                self.draw_menu_modal()
            elif self.modal == "confirm":
                self.draw_confirm_modal()
            elif self.modal == "osk":
                self.draw_osk_modal()
            elif self.modal == "help":
                self.draw_help_modal()
        elif self.modal == "img_view":
            self.draw_image_viewer()
        else:
            self.draw_command_ribbon()
            self.draw_address_bar()
            self.draw_left_tree()
            self.draw_right_files()
            self.draw_status_and_footer()

            if self.modal == "menu":
                self.draw_menu_modal()
            elif self.modal == "confirm":
                self.draw_confirm_modal()
            elif self.modal == "properties":
                self.draw_properties_modal()
            elif self.modal == "progress":
                self.draw_progress_modal()
            elif self.modal == "osk":
                self.draw_osk_modal()
            elif self.modal == "help":
                self.draw_help_modal()

        self.draw_toast()
        self.draw_drag_overlay()
        self.draw_mouse_cursor()
        sdl.SDL_RenderPresent(self.rend)

    # -----------------------------------------------------------------------
    # Main Loop & Clean Teardown
    # -----------------------------------------------------------------------
    def run(self):
        def _sig(_s, _f):
            self.running = False
        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)

        try:
            while self.running:
                t0 = time.time()
                self.poll_inputs()
                self.update()
                self.render()
                dt = time.time() - t0
                if dt < 0.025:
                    time.sleep(0.025 - dt)
        finally:
            self.cleanup()

    def cleanup(self):
        self._save_state()
        self.stop_audio_preview()
        if self.iv_tex:
            sdl.SDL_DestroyTexture(self.iv_tex)
            self.iv_tex = None
        if self.img_doc:
            self.img_doc.close()
        if self.cursor_arrow_tex:
            sdl.SDL_DestroyTexture(self.cursor_arrow_tex)
            self.cursor_arrow_tex = None
        if self.cursor_hres_tex:
            sdl.SDL_DestroyTexture(self.cursor_hres_tex)
            self.cursor_hres_tex = None
        if self.cursor_vres_tex:
            sdl.SDL_DestroyTexture(self.cursor_vres_tex)
            self.cursor_vres_tex = None
        self.thumbs.clear()
        for _, (t, _, _) in list(self.text_cache.items()):
            sdl.SDL_DestroyTexture(t)
        self.text_cache.clear()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        for f in (
            self.font_h1, self.font_bold, self.font_body,
            self.font_small, self.font_sbold, self.font_mono, self.font_key,
        ):
            if f:
                ttf.TTF_CloseFont(f)
        img.IMG_Quit()
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()


def main():
    app = FileExplorerApp()
    app.run()


if __name__ == "__main__":
    main()
