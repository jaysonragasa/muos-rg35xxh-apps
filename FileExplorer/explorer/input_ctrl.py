#!/usr/bin/env python3
"""Explorer Input Controller: Gamepad, Mouse + B-Slow, Drag-and-Drop, Modals & OSK."""

import ctypes
import os
import time

import code_editor as ce
import image_editor as ie
from explorer.constants import *  # noqa: F401,F403
from explorer.sdl_gfx import sdl, SDL_Event


class ExplorerInputMixin:
    """Handles D-Pad, gamepad buttons, USB/stick mouse, B-slow precision & drag-and-drop."""

    def open_osk(self, title: str, initial: str, callback, max_len: int = 48, return_modal=None, inline: bool = False):
        self.osk_title = title
        self.osk_text = initial
        self.osk_caps = False
        self.osk_sym = False
        self.osk_max_len = max_len
        self.osk_return_modal = return_modal
        self.osk_inline = inline
        self.dragging_osk_splitter = False
        self.osk_row = 1
        self.osk_col = 0
        self.osk_callback = callback
        self.modal = "osk"
        if return_modal == "text_view":
            self._ed_ensure_cursor_visible()

    def _osk_active_rows(self):
        if self.osk_inline:
            return OSK_ED_SYM_ROWS if self.osk_sym else OSK_ED_ROWS
        return OSK_SYM_ROWS if self.osk_sym else OSK_ROWS

    def open_confirm(self, title: str, lines: list[str], callback, return_modal=None):
        self.confirm_title = title
        self.confirm_lines = lines
        self.confirm_yes_sel = False
        self.confirm_callback = callback
        self.confirm_return_modal = return_modal
        self.modal = "confirm"

    def open_help(self, tab: int = 0, return_modal=None):
        self.help_tab = max(0, min(len(HELP_TABS) - 1, tab))
        self.help_scroll = 0
        self.help_return_modal = return_modal
        self.modal = "help"

    def open_context_menu(self):
        items = []
        in_real_dir = (self.current_path != VIRTUAL_THIS_PC)
        vis = self._visible_entries()
        cur = vis[self.file_sel] if (self.focus_pane == "files" and 0 <= self.file_sel < len(vis)) else None
        targets = self._target_paths() if self.focus_pane == "files" else []

        if cur and not cur["is_dir"]:
            items.append(("open", f"Open / Preview  ({cur['type_label']})"))
            if cur["kind"] == "image":
                items.append(("edit_img", "Edit Image (Resize/Crop/Draw)"))
            else:
                items.append(("edit", "Edit Code / Text"))
        if in_real_dir and vis:
            if len(self.selected_paths) < len(vis):
                items.append(("sel_all", f"Select All ({len(vis)} items)"))
            if self.selected_paths:
                items.append(("sel_clear", f"Clear Selection ({len(self.selected_paths)})"))
        if targets and in_real_dir:
            cnt_lbl = f" ({len(targets)} items)" if len(targets) > 1 else ""
            items.append(("copy", f"Copy{cnt_lbl}"))
            items.append(("cut", f"Cut{cnt_lbl}"))
        if self.clipboard and in_real_dir:
            items.append(("paste", f"Paste {len(self.clipboard['paths'])} item(s) here"))
        if cur and in_real_dir and len(targets) == 1:
            items.append(("rename", "Rename"))
        if targets and in_real_dir:
            items.append(("delete", f"Delete{f' ({len(targets)})' if len(targets) > 1 else ''}"))
        if cur and cur["kind"] == "archive" and in_real_dir:
            items.append(("extract", "Extract to Subfolder"))
            items.append(("extract_here", "Extract Here (Direct)"))
        if targets and in_real_dir:
            items.append(("zip", "Compress to .ZIP"))
            items.append(("7z", "Compress to .7Z"))
        if in_real_dir:
            items.append(("new_folder", "New Folder"))
            items.append(("new_file", "New Empty File"))
            items.append(("search", f"Filter Folder{f' ({self.search_filter})' if self.search_filter else ''}"))
            pinned_paths = {p for _, p in self.pinned}
            if self.current_path in pinned_paths:
                items.append(("unpin", "Unpin Folder from Quick Access"))
            else:
                items.append(("pin", "Pin Folder to Quick Access"))
        if cur:
            items.append(("props", "Properties"))
        if self.audio_proc:
            items.append(("stop_audio", f"Stop Audio ({self.audio_name[:18]})"))
        items.append(("sort", f"Sort By: {SORT_MODES[self.sort_idx][1]} ({'Desc' if self.sort_desc else 'Asc'})"))
        items.append(("view", f"View Layout: {VIEW_MODES[self.view_idx][1]}"))
        items.append(("hidden", f"Hidden Files: {'Shown' if self.show_hidden else 'Hidden'}"))
        items.append(("help", "Help / Controls Guide"))
        items.append(("quit", "Exit File Explorer"))

        self.menu_items = items
        self.menu_idx = 0
        self.menu_return_modal = None
        self.modal = "menu"

    def exec_menu_action(self, act: str):
        ret_modal = self.menu_return_modal
        self.menu_return_modal = None
        self.modal = ret_modal
        vis = self._visible_entries()
        cur = vis[self.file_sel] if 0 <= self.file_sel < len(vis) else None
        targets = self._target_paths()

        # Editor context menu actions
        if act == "ed_save":
            self._ed_save()
            return
        elif act == "ed_edit_line":
            self._ed_edit_current_line()
            return
        elif act == "ed_ins_line":
            self._ed_insert_line_below()
            return
        elif act == "ed_dup_line":
            self._ed_duplicate_line()
            return
        elif act == "ed_del_line":
            self._ed_delete_line()
            return
        elif act == "ed_indent":
            self._ed_indent_line(+1)
            return
        elif act == "ed_dedent":
            self._ed_indent_line(-1)
            return
        elif act == "ed_fold_toggle":
            self._ed_toggle_fold()
            return
        elif act == "ed_fold_all":
            self._ed_fold_all()
            return
        elif act == "ed_unfold_all":
            self._ed_unfold_all()
            return
        elif act == "ed_fmt_json":
            self._ed_format_json()
            return
        elif act == "ed_undo":
            self._ed_undo()
            return
        elif act == "ed_help":
            self.open_help(tab=2, return_modal="text_view")
            return
        elif act == "ed_close":
            self._ed_request_close()
            return

        # Drop context menu actions (A+X drag-and-drop!)
        if act in ("drop_copy", "drop_move", "drop_cancel"):
            pd = self.pending_drop
            self.pending_drop = None
            if pd and act == "drop_copy":
                self.do_transfer_to(pd[0], pd[1], mode="copy")
            elif pd and act == "drop_move":
                self.do_transfer_to(pd[0], pd[1], mode="move")
            return

        # Image Editor menu actions
        if act.startswith("ie_open::"):
            self.open_image_editor(act[len("ie_open::"):])
            return
        elif act == "ie_open_path":
            def _op_p(p):
                p = p.strip()
                if p and os.path.isfile(p):
                    self.open_image_editor(p)
                else:
                    self.show_toast("Image file not found", 1.8)
            self.open_osk("Open Image Path", self.img_doc.path or "/mnt/mmc/", _op_p, max_len=160, return_modal="img_edit")
            return
        elif act == "ie_open_pick":
            self._ie_open_picker()
            return
        elif act == "ie_save":
            self._ie_save()
            return
        elif act == "ie_save_as":
            self._ie_save_as()
            return
        elif act == "ie_tool_pencil":
            self._ie_set_tool("pencil")
            return
        elif act == "ie_toggle_aa":
            self.ie_aa = not self.ie_aa
            self.show_toast(f"Anti-Aliasing: {'ON' if self.ie_aa else 'OFF'}", 1.3)
            return
        elif act == "ie_size_up":
            self.ie_size = min(32, self.ie_size + 1)
            return
        elif act == "ie_size_dn":
            self.ie_size = max(1, self.ie_size - 1)
            return
        elif act == "ie_tool_crop":
            self._ie_set_tool("crop")
            return
        elif act == "ie_tool_resize":
            self._ie_set_tool("resize")
            return
        elif act == "ie_tool_bc":
            self._ie_set_tool("bc")
            return
        elif act == "ie_tool_pick":
            self._ie_set_tool("pick")
            return
        elif act == "ie_tool_pan":
            self._ie_set_tool("pan")
            return
        elif act == "ie_undo":
            if self.img_doc.undo():
                self.show_toast("Undo applied", 1.2)
            else:
                self.show_toast("Nothing to undo", 1.2)
            return
        elif act == "ie_help":
            self.open_help(tab=3, return_modal="img_edit")
            return
        elif act == "ie_close":
            self._ie_request_close()
            return

        if act == "open" and cur:
            self.open_entry(cur)
        elif act == "edit_img" and cur and not cur["is_dir"]:
            self.open_image_editor(cur["path"])
        elif act == "edit" and cur and not cur["is_dir"]:
            self.open_text_viewer(cur["path"])
        elif act == "sel_all":
            self.selected_paths = {e["path"] for e in vis}
            self.show_toast(f"Selected {len(self.selected_paths)} item(s)", 1.4)
        elif act == "sel_clear":
            self.selected_paths.clear()
            self.show_toast("Selection cleared", 1.2)
        elif act == "copy" and targets:
            self.clipboard = {"mode": "copy", "paths": list(targets)}
            self.selected_paths.clear()
            self.show_toast(f"Copied {len(targets)} item(s)", 1.6)
        elif act == "cut" and targets:
            self.clipboard = {"mode": "cut", "paths": list(targets)}
            self.selected_paths.clear()
            self.show_toast(f"Cut {len(targets)} item(s)", 1.6)
        elif act == "paste":
            self.do_paste()
        elif act == "rename" and cur:
            old_path = cur["path"]
            def _do_ren(new_name):
                new_name = new_name.strip().replace("/", "")
                if not new_name or new_name == cur["name"]:
                    return
                dst = os.path.join(self.current_path, new_name)
                try:
                    os.rename(old_path, dst)
                    self._invalidate_caches()
                    self._load_directory(self.current_path, push_history=False, sync_tree=True, keep_sel_name=new_name)
                    self.show_toast(f"Renamed to {new_name}", 1.6)
                except OSError as exc:
                    self.show_toast(f"Rename failed: {exc}", 2.2)
            self.open_osk("Rename Item", cur["name"], _do_ren)
        elif act == "delete" and targets:
            sample = os.path.basename(targets[0].rstrip("/"))
            desc = f"\"{sample}\"" if len(targets) == 1 else f"{len(targets)} items (including \"{sample}\")"
            self.open_confirm(
                "Confirm Permanent Delete",
                [f"Permanently delete {desc}?", "This action cannot be undone."],
                lambda: self.do_delete(targets),
            )
        elif act == "extract" and cur:
            self.do_extract(cur["path"], into_subfolder=True)
        elif act == "extract_here" and cur:
            self.do_extract(cur["path"], into_subfolder=False)
        elif act == "zip" and targets:
            self.do_compress_zip(targets)
        elif act == "7z" and targets:
            self.do_compress_7z(targets)
        elif act == "new_folder":
            def _mk_dir(name):
                name = name.strip().replace("/", "")
                if not name:
                    return
                try:
                    os.makedirs(os.path.join(self.current_path, name), exist_ok=False)
                    self._invalidate_caches()
                    self._load_directory(self.current_path, push_history=False, sync_tree=True, keep_sel_name=name)
                    self.show_toast(f"Created folder: {name}", 1.6)
                except OSError as exc:
                    self.show_toast(f"Failed: {exc}", 2.2)
            self.open_osk("Create New Folder", "New Folder", _mk_dir)
        elif act == "new_file":
            def _mk_file(name):
                name = name.strip().replace("/", "")
                if not name:
                    return
                try:
                    with open(os.path.join(self.current_path, name), "x"):
                        pass
                    self._load_directory(self.current_path, push_history=False, sync_tree=False, keep_sel_name=name)
                    self.show_toast(f"Created file: {name}", 1.6)
                except OSError as exc:
                    self.show_toast(f"Failed: {exc}", 2.2)
            self.open_osk("Create New File", "notes.txt", _mk_file)
        elif act == "search":
            def _set_q(q):
                self.search_filter = q.strip()
                self.file_sel = 0
                self.file_scroll = 0
                self._ensure_file_visible()
            self.open_osk("Filter Current Folder", self.search_filter, _set_q)
        elif act == "pin":
            lbl = os.path.basename(self.current_path.rstrip("/")) or self.current_path
            self.pinned.append((lbl, self.current_path))
            self._save_state()
            self._rebuild_tree()
            self.show_toast(f"Pinned {lbl} to Quick Access", 1.6)
        elif act == "unpin":
            self.pinned = [(l, p) for l, p in self.pinned if p != self.current_path]
            self._save_state()
            self._rebuild_tree()
            self.show_toast("Unpinned from Quick Access", 1.6)
        elif act == "props" and cur:
            self.open_properties(cur)
        elif act == "stop_audio":
            self.stop_audio_preview()
            self.show_toast("Audio stopped", 1.4)
        elif act == "sort":
            self.sort_idx = (self.sort_idx + 1) % len(SORT_MODES)
            self._save_state()
            if self.current_path != VIRTUAL_THIS_PC:
                self.entries = self._sort_entries(self.entries)
            self.show_toast(f"Sorted by {SORT_MODES[self.sort_idx][1]}", 1.5)
        elif act == "view":
            self.view_idx = (self.view_idx + 1) % len(VIEW_MODES)
            self._save_state()
            self._ensure_file_visible()
            self.show_toast(f"View: {VIEW_MODES[self.view_idx][1]}", 1.5)
        elif act == "hidden":
            self.show_hidden = not self.show_hidden
            self._save_state()
            self._invalidate_caches()
            self._rebuild_tree()
            self._load_directory(self.current_path, push_history=False, sync_tree=False)
            self.show_toast(f"Hidden files: {'Shown' if self.show_hidden else 'Hidden'}", 1.5)
        elif act == "help":
            self.open_help(tab=0, return_modal=None)
        elif act == "quit":
            self.running = False

    # -----------------------------------------------------------------------
    # Input Handling
    # -----------------------------------------------------------------------
    def on_dpad(self, dx: int, dy: int):
        if self.modal == "progress":
            return

        if self.modal == "menu":
            if dy != 0 and self.menu_items:
                self.menu_idx = (self.menu_idx + dy) % len(self.menu_items)
            return

        if self.modal == "confirm":
            if dx != 0:
                self.confirm_yes_sel = not self.confirm_yes_sel
            return

        if self.modal == "osk":
            rows = self._osk_active_rows()
            if dy != 0:
                self.osk_row = (self.osk_row + dy) % len(rows)
                self.osk_col = min(self.osk_col, len(rows[self.osk_row]) - 1)
            elif dx != 0:
                self.osk_col = (self.osk_col + dx) % len(rows[self.osk_row])
            return

        if self.modal == "text_view":
            if dy != 0 and self.ed_vis_rows:
                vidx = self._ed_cursor_vis_index()
                nv = max(0, min(len(self.ed_vis_rows) - 1, vidx + dy))
                self.ed_cur_line = self.ed_vis_rows[nv][0]
                self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[self.ed_cur_line]))
                self._ed_ensure_cursor_visible()
            elif dx != 0:
                self.tv_hscroll = max(0, self.tv_hscroll + dx * 6)
            return

        if self.modal == "img_view":
            if dx != 0 and len(self.iv_paths) > 1:
                self._load_image_viewer_idx(self.iv_idx + dx)
            elif dy != 0:
                self.iv_zoom = max(0.5, min(3.0, self.iv_zoom - dy * 0.25))
            return

        if self.modal == "img_edit":
            if self.ie_tool == "bc":
                if dy != 0:
                    self.ie_bc_focus = 1 - self.ie_bc_focus
                elif dx != 0:
                    if self.ie_bc_focus == 0:
                        self.ie_bright = max(-100, min(100, self.ie_bright + dx * 5))
                    else:
                        self.ie_contrast = max(-100, min(100, self.ie_contrast + dx * 5))
                    self.img_doc.update_bc_preview(self.ie_bright, self.ie_contrast)
            elif self.ie_tool == "crop":
                step = max(2, min(self.img_doc.w, self.img_doc.h) // 40)
                if dx != 0:
                    self.ie_crop[2] = max(self.ie_crop[0] + 4, min(self.img_doc.w, self.ie_crop[2] + dx * step))
                if dy != 0:
                    self.ie_crop[3] = max(self.ie_crop[1] + 4, min(self.img_doc.h, self.ie_crop[3] + dy * step))
            elif self.ie_tool == "resize":
                step = 16
                if dx != 0:
                    self.ie_res_w = max(1, min(4096, self.ie_res_w + dx * step))
                    if self.ie_res_lock and self.img_doc.w > 0:
                        self.ie_res_h = max(1, min(4096, int(round(self.ie_res_w * self.img_doc.h / self.img_doc.w))))
                elif dy != 0:
                    self.ie_res_h = max(1, min(4096, self.ie_res_h - dy * step))
                    if self.ie_res_lock and self.img_doc.h > 0:
                        self.ie_res_w = max(1, min(4096, int(round(self.ie_res_h * self.img_doc.w / self.img_doc.h))))
            else:
                # Pan canvas smoothly with D-pad
                self.ie_pan_x -= dx * 24
                self.ie_pan_y -= dy * 24
            return

        if self.modal == "properties":
            return

        if self.modal == "help":
            if dx != 0:
                self.help_tab = (self.help_tab + dx) % len(HELP_TABS)
                self.help_scroll = 0
            elif dy != 0:
                rows_n = len(HELP_TABS[self.help_tab][1])
                self.help_scroll = max(0, min(max(0, rows_n - 11), self.help_scroll + dy))
            return

        # -------- LEFT FOLDER TREE --------
        if self.focus_pane == "tree":
            if dy != 0 and self.tree_nodes:
                self.tree_sel = (self.tree_sel + dy) % len(self.tree_nodes)
                self._ensure_tree_visible()
                nd = self.tree_nodes[self.tree_sel]
                if nd["path"] and nd["path"] != self.current_path:
                    self._load_directory(nd["path"], push_history=True, sync_tree=False)
            elif dx > 0 and self.tree_nodes:
                nd = self.tree_nodes[self.tree_sel]
                if nd["expandable"] and not nd["expanded"]:
                    self.tree_expanded.add(nd["key"])
                    self._rebuild_tree(keep_key=nd["key"])
                else:
                    # Already expanded or leaf -> jump smoothly into Right File Panel!
                    self.focus_pane = "files"
            elif dx < 0 and self.tree_nodes:
                nd = self.tree_nodes[self.tree_sel]
                if nd["expandable"] and nd["expanded"]:
                    self.tree_expanded.discard(nd["key"])
                    self._rebuild_tree(keep_key=nd["key"])
                elif nd["parent"]:
                    # Jump up to parent node in tree (exact Windows Explorer behavior!)
                    for i, pn in enumerate(self.tree_nodes):
                        if pn["key"] == nd["parent"]:
                            self.tree_sel = i
                            self._ensure_tree_visible()
                            if pn["path"]:
                                self._load_directory(pn["path"], push_history=True, sync_tree=False)
                            break

        # -------- RIGHT FILE PANEL --------
        else:
            items = self._visible_entries()
            n = len(items)
            cols, _ = self._file_view_metrics()
            if cols == 1:
                if dy != 0 and n > 0:
                    self.file_sel = (self.file_sel + dy) % n
                    self._ensure_file_visible()
                elif dx < 0:
                    self.focus_pane = "tree"
            else:
                if dy != 0 and n > 0:
                    nxt = self.file_sel + dy * cols
                    if 0 <= nxt < n:
                        self.file_sel = nxt
                        self._ensure_file_visible()
                elif dx != 0 and n > 0:
                    if dx < 0 and (self.file_sel % cols == 0):
                        self.focus_pane = "tree"
                    else:
                        nxt = self.file_sel + dx
                        if 0 <= nxt < n:
                            self.file_sel = nxt
                            self._ensure_file_visible()

    def on_button(self, btn: int):
        if (self.btn_held.get(BTN_F) and btn == BTN_START) or (
            self.btn_held.get(BTN_START) and btn == BTN_F
        ):
            self.running = False
            return

        if self.modal == "progress":
            return

        if self.modal == "menu":
            if btn in (BTN_B, BTN_X, BTN_START):
                self.modal = self.menu_return_modal
                self.menu_return_modal = None
            elif btn == BTN_A and self.menu_items:
                self.exec_menu_action(self.menu_items[self.menu_idx][0])
            return

        if self.modal == "confirm":
            if btn == BTN_B:
                self.modal = self.confirm_return_modal
                self.confirm_return_modal = None
            elif btn == BTN_A:
                cb = self.confirm_callback if self.confirm_yes_sel else None
                ret_m = self.confirm_return_modal
                self.confirm_return_modal = None
                self.modal = None if cb else ret_m
                if cb:
                    cb()
            return

        if self.modal == "properties":
            if btn in (BTN_A, BTN_B, BTN_X):
                self.modal = None
            return

        if self.modal == "help":
            if btn in (BTN_B, BTN_X, BTN_START):
                self.modal = self.help_return_modal
                self.help_return_modal = None
            elif btn == BTN_L1:
                self.help_tab = (self.help_tab - 1) % len(HELP_TABS)
                self.help_scroll = 0
            elif btn == BTN_R1:
                self.help_tab = (self.help_tab + 1) % len(HELP_TABS)
                self.help_scroll = 0
            return

        if self.modal == "text_view":
            if btn == BTN_B:
                self._ed_request_close()
            elif btn == BTN_A:
                self._ed_edit_current_line()
            elif btn == BTN_Y:
                self._ed_toggle_fold()
            elif btn == BTN_X:
                self._ed_open_menu()
            elif btn == BTN_START:
                self._ed_save()
            elif btn == BTN_SELECT:
                if self.ed_lang == "json":
                    self._ed_format_json()
                else:
                    self._ed_insert_line_below()
            elif btn == BTN_L1:
                self._ed_fold_all()
            elif btn == BTN_R1:
                self._ed_unfold_all()
            elif btn == BTN_L2 and self.ed_vis_rows:
                vidx = max(0, self._ed_cursor_vis_index() - 18)
                self.ed_cur_line = self.ed_vis_rows[vidx][0]
                self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[self.ed_cur_line]))
                self._ed_ensure_cursor_visible()
            elif btn == BTN_R2 and self.ed_vis_rows:
                vidx = min(len(self.ed_vis_rows) - 1, self._ed_cursor_vis_index() + 18)
                self.ed_cur_line = self.ed_vis_rows[vidx][0]
                self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[self.ed_cur_line]))
                self._ed_ensure_cursor_visible()
            return

        if self.modal == "img_view":
            if btn in (BTN_B, BTN_X):
                if self.iv_tex:
                    sdl.SDL_DestroyTexture(self.iv_tex)
                    self.iv_tex = None
                self.modal = None
            elif btn in (BTN_A, BTN_Y) and self.iv_paths:
                self.open_image_editor(self.iv_paths[self.iv_idx])
            elif btn == BTN_L1 and len(self.iv_paths) > 1:
                self._load_image_viewer_idx(self.iv_idx - 1)
            elif btn == BTN_R1 and len(self.iv_paths) > 1:
                self._load_image_viewer_idx(self.iv_idx + 1)
            return

        if self.modal == "img_edit":
            if btn == BTN_B:
                if self.ie_tool in ("crop", "resize", "bc"):
                    self._ie_set_tool("pencil")
                else:
                    self._ie_request_close()
            elif btn == BTN_X:
                self._ie_open_menu()
            elif btn == BTN_Y:
                self.ie_aa = not self.ie_aa
                self.show_toast(f"Pencil Anti-Aliasing: {'ON' if self.ie_aa else 'OFF'}", 1.3)
            elif btn == BTN_L1:
                self.ie_size = max(1, self.ie_size - 1)
                self.show_toast(f"Pencil Size: {self.ie_size}px", 1.1)
            elif btn == BTN_R1:
                self.ie_size = min(32, self.ie_size + 1)
                self.show_toast(f"Pencil Size: {self.ie_size}px", 1.1)
            elif btn == BTN_L2:
                self.ie_zoom = max(0.25, round(self.ie_zoom / 1.25, 2))
            elif btn == BTN_R2:
                self.ie_zoom = min(8.0, round(self.ie_zoom * 1.25, 2))
            elif btn == BTN_SELECT:
                order = ["pencil", "crop", "resize", "bc", "pick", "pan"]
                nxt = order[(order.index(self.ie_tool) + 1) % len(order)]
                self._ie_set_tool(nxt)
            elif btn == BTN_START:
                if self.ie_tool == "crop":
                    self._ie_apply_crop()
                elif self.ie_tool == "resize":
                    self._ie_apply_resize()
                elif self.ie_tool == "bc":
                    if self.img_doc.commit_bc_preview(self.ie_bright, self.ie_contrast):
                        self.show_toast("Brightness/Contrast applied", 1.6)
                    self.ie_bright = 0
                    self.ie_contrast = 0
                    self.ie_tool = "pencil"
                else:
                    self._ie_save()
            return

        if self.modal == "osk":
            rows = self._osk_active_rows()
            if btn == BTN_B:
                self.osk_inline = False
                self.modal = self.osk_return_modal
                self.osk_return_modal = None
            elif btn == BTN_START:
                if self.osk_inline:
                    self._ed_save()
                else:
                    cb, txt, ret_m = self.osk_callback, self.osk_text, self.osk_return_modal
                    self.osk_return_modal = None
                    self.osk_inline = False
                    self.modal = ret_m
                    if cb:
                        cb(txt)
            elif btn == BTN_Y:
                if self.osk_inline:
                    self._ed_handle_key(8, 0)
                else:
                    self.osk_text = self.osk_text[:-1]
            elif btn == BTN_X:
                self.osk_caps = not self.osk_caps
            elif btn == BTN_L2 and self.osk_inline:
                self._ed_handle_key(1073741904, 0)
            elif btn == BTN_R2 and self.osk_inline:
                self._ed_handle_key(1073741903, 0)
            elif btn in (BTN_L1, BTN_R1):
                self.osk_sym = not self.osk_sym
                new_rows = self._osk_active_rows()
                self.osk_row = min(self.osk_row, len(new_rows) - 1)
                self.osk_col = min(self.osk_col, len(new_rows[self.osk_row]) - 1)
            elif btn == BTN_A:
                key = rows[self.osk_row][self.osk_col]
                if key == "CAPS":
                    self.osk_caps = not self.osk_caps
                elif key in ("SYM", "ABC"):
                    self.osk_sym = not self.osk_sym
                    new_rows = self._osk_active_rows()
                    self.osk_row = min(self.osk_row, len(new_rows) - 1)
                    self.osk_col = min(self.osk_col, len(new_rows[self.osk_row]) - 1)
                elif key == "SPACE":
                    if self.osk_inline:
                        self._ed_handle_text_input(" ")
                    elif len(self.osk_text) < self.osk_max_len:
                        self.osk_text += " "
                elif key == "TAB":
                    if self.osk_inline:
                        self._ed_handle_key(9, 0)
                elif key == "BKSP":
                    if self.osk_inline:
                        self._ed_handle_key(8, 0)
                    else:
                        self.osk_text = self.osk_text[:-1]
                elif key == "CLEAR":
                    self.osk_text = ""
                elif key == "ENTER":
                    if self.osk_inline:
                        self._ed_handle_key(13, 0)
                elif key == "OK":
                    cb, txt, ret_m = self.osk_callback, self.osk_text, self.osk_return_modal
                    self.osk_return_modal = None
                    self.osk_inline = False
                    self.modal = ret_m
                    if cb:
                        cb(txt)
                else:
                    ch = key.upper() if (self.osk_caps and not self.osk_sym) else key
                    if self.osk_inline:
                        self._ed_handle_text_input(ch)
                    elif len(self.osk_text) < self.osk_max_len:
                        self.osk_text += ch
            return

        # -------- MAIN EXPLORER INPUTS --------
        if btn == BTN_L1:
            self.focus_pane = "tree"
        elif btn == BTN_R1:
            self.focus_pane = "files"
        elif btn == BTN_L2:
            self.navigate_back()
        elif btn == BTN_R2:
            self.navigate_forward()
        elif btn in (BTN_X, BTN_START):
            self.open_context_menu()
        elif btn == BTN_SELECT:
            # Quick cycle View Mode (Details -> Icons -> Compact)
            self.view_idx = (self.view_idx + 1) % len(VIEW_MODES)
            self._save_state()
            self._ensure_file_visible()
            self.show_toast(f"View: {VIEW_MODES[self.view_idx][1]}", 1.4)
        elif btn == BTN_A:
            if self.focus_pane == "tree" and self.tree_nodes:
                nd = self.tree_nodes[self.tree_sel]
                if nd["expandable"]:
                    if nd["expanded"]:
                        self.tree_expanded.discard(nd["key"])
                    else:
                        self.tree_expanded.add(nd["key"])
                    self._rebuild_tree(keep_key=nd["key"])
                if nd["path"]:
                    self._load_directory(nd["path"], push_history=True, sync_tree=False)
                    if not nd["expandable"]:
                        self.focus_pane = "files"
            else:
                vis = self._visible_entries()
                if 0 <= self.file_sel < len(vis):
                    self.open_entry(vis[self.file_sel])
        elif btn == BTN_Y:
            if self.focus_pane == "files" and self.current_path != VIRTUAL_THIS_PC:
                vis = self._visible_entries()
                if 0 <= self.file_sel < len(vis):
                    p = vis[self.file_sel]["path"]
                    if p in self.selected_paths:
                        self.selected_paths.remove(p)
                    else:
                        self.selected_paths.add(p)
            elif self.focus_pane == "tree":
                self.focus_pane = "files"
        elif btn == BTN_B:
            if self.search_filter:
                self.search_filter = ""
                self._ensure_file_visible()
            elif self.selected_paths:
                self.selected_paths.clear()
                self.show_toast("Selection cleared", 1.2)
            elif self.focus_pane == "files" and self.current_path != VIRTUAL_THIS_PC:
                self.navigate_up()
            else:
                now = time.time()
                if now < self.exit_confirm_until:
                    self.running = False
                else:
                    self.exit_confirm_until = now + 2.2
                    self.show_toast("Press B again to Exit (or F+START)", 2.2)

    def poll_inputs(self):
        now = time.time()
        dt = max(0.001, min(0.08, now - self.last_frame_time))
        self.last_frame_time = now

        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.running = False
            elif etype == 0x400:  # SDL_MOUSEMOTION
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
            elif etype == 0x401:  # SDL_MOUSEBUTTONDOWN
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
                self._on_mouse_down(mbtn, mx, my)
            elif etype == 0x402:  # SDL_MOUSEBUTTONUP
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_up(mbtn, mx, my)
            elif etype == 0x403:  # SDL_MOUSEWHEEL
                wy = int.from_bytes(ev.raw[20:24], "little", signed=True)
                direction = int.from_bytes(ev.raw[24:28], "little", signed=False)
                if direction == 1:
                    wy = -wy
                if wy != 0:
                    self._on_mouse_wheel(wy)
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if btn == BTN_B:
                    # Defer B tap to release so holding B + Stick slows the cursor without going up/quitting
                    self.b_used_as_mod = False
                elif btn == BTN_L3:
                    # Stick click = Left Mouse Click at cursor
                    self.mouse_active = True
                    self.mouse_visible = True
                    self.mouse_last_move = now
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    self._on_mouse_down(1, int(self.mouse_x), int(self.mouse_y))
                elif btn == BTN_A and self.mouse_active and self.mouse_visible:
                    # When cursor is active, A acts as Left Click / Select / Start Drag (or Draw in Image Editor)!
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    self._on_mouse_down(1, int(self.mouse_x), int(self.mouse_y))
                elif btn == BTN_X and (self.drag_arm is not None or self.drag_active):
                    # A + X held during drag -> show Copy/Move/Cancel Drop Context Menu on drop!
                    self.drag_ask_menu = True
                elif btn == BTN_X and self.mouse_active and self.mouse_visible and self.modal is None:
                    # Right-click / context menu at cursor (or start A+X drag if A held)
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    self._on_mouse_down(3, int(self.mouse_x), int(self.mouse_y))
                else:
                    if self.btn_held.get(BTN_B) and btn != BTN_B:
                        self.b_used_as_mod = True
                    self.on_button(btn)
            elif etype == 0x604:  # SDL_JOYBUTTONUP
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
                if btn == BTN_B:
                    was_mod = self.b_used_as_mod
                    self.b_used_as_mod = False
                    self.mouse_slow = False
                    if not was_mod:
                        self.on_button(BTN_B)
                elif btn in (BTN_A, BTN_L3):
                    if (
                        self.dragging_splitter or self.dragging_osk_splitter
                        or self.drag_arm is not None or self.drag_active
                        or self.ie_drawing or self.ie_cropping or self.ie_panning or self.ie_dragging_slider
                    ):
                        self._on_mouse_up(1, int(self.mouse_x), int(self.mouse_y))
                elif btn == BTN_X:
                    if self.drag_arm is not None and self.drag_arm.get("mbtn") == 3:
                        self._on_mouse_up(3, int(self.mouse_x), int(self.mouse_y))
            elif etype == 0x303:  # SDL_TEXTINPUT (physical USB/BT keyboard text)
                raw_txt = bytes(ev.raw[12:44]).split(b"\x00", 1)[0].decode("utf-8", "ignore")
                if raw_txt:
                    if self.modal == "text_view" or (self.modal == "osk" and self.osk_inline):
                        self._ed_handle_text_input(raw_txt)
                    elif self.modal == "osk":
                        if len(self.osk_text) + len(raw_txt) <= self.osk_max_len:
                            self.osk_text += raw_txt
            elif etype == 0x300:  # SDL_KEYDOWN
                sym = int.from_bytes(ev.raw[20:24], "little")
                mod = int.from_bytes(ev.raw[24:26], "little")
                if self.modal == "text_view" or (self.modal == "osk" and self.osk_inline):
                    if self.modal == "osk" and sym == 27:
                        self.on_button(BTN_B)
                    else:
                        self._ed_handle_key(sym, mod)
                elif self.modal == "osk":
                    if sym == 27:
                        self.on_button(BTN_B)
                    elif sym == 13:
                        self.on_button(BTN_START)
                    elif sym == 8:
                        self.osk_text = self.osk_text[:-1]
                else:
                    if sym in (27, 113):
                        self.on_button(BTN_B)
                    elif sym == 1073741906:
                        self.mouse_active = False
                        self.on_dpad(0, -1)
                    elif sym == 1073741905:
                        self.mouse_active = False
                        self.on_dpad(0, 1)
                    elif sym == 1073741904:
                        self.mouse_active = False
                        self.on_dpad(-1, 0)
                    elif sym == 1073741903:
                        self.mouse_active = False
                        self.on_dpad(1, 0)
                    elif sym in (13, 32):
                        self.on_button(BTN_A)

        # ---- D-Pad (Hat 0) discrete navigation ----
        dx, dy = 0, 0
        stick_moved = False
        b_held = bool(self.btn_held.get(BTN_B))
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1:
                dy = -1
            elif hat & 4:
                dy = 1
            elif hat & 8:
                dx = -1
            elif hat & 2:
                dx = 1

            # ---- Left Analog Stick -> Smooth Windows Mouse Cursor ----
            # Hold B + Stick for slow precision movement!
            if self.joy_num_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                deadzone = 4500.0
                mag = (ax0 * ax0 + ax1 * ax1) ** 0.5
                if mag > deadzone:
                    stick_moved = True
                    norm = min(1.0, (mag - deadzone) / (32767.0 - deadzone))
                    ux, uy = ax0 / mag, ax1 / mag
                    if b_held:
                        self.b_used_as_mod = True
                        self.mouse_slow = True
                        speed = 82.0 * (norm ** 1.15)
                    else:
                        self.mouse_slow = False
                        speed = 380.0 * (norm ** 1.45)
                    nx = max(0.0, min(SCREEN_W - 1.0, self.mouse_x + ux * speed * dt))
                    ny = max(0.0, min(SCREEN_H - 1.0, self.mouse_y + uy * speed * dt))
                    self._on_mouse_move(nx, ny)
                else:
                    self.mouse_slow = bool(b_held and self.b_used_as_mod and self.mouse_visible)

            # ---- Right Analog Stick -> Smooth Pane / Viewer Scroll ----
            if self.joy_num_axes >= 4:
                ry_ax = sdl.SDL_JoystickGetAxis(self.joy, 3)
                if abs(ry_ax) > 12000 and now >= self.rstick_next_scroll:
                    step = 1 if ry_ax < 0 else -1
                    self._on_mouse_wheel(step)
                    rate = 0.055 if abs(ry_ax) > 26000 else 0.115
                    self.rstick_next_scroll = now + rate

        cur = (dx, dy)
        if cur != (0, 0):
            # Switching back to D-Pad navigation cleanly
            self.mouse_active = False
            if cur != self.dpad_dir:
                self.dpad_dir = cur
                self.dpad_repeat_count = 0
                self.dpad_next_repeat = now + 0.28
                self.on_dpad(dx, dy)
            elif now >= self.dpad_next_repeat:
                self.dpad_repeat_count += 1
                self.dpad_next_repeat = now + (0.045 if self.dpad_repeat_count > 7 else 0.095)
                self.on_dpad(dx, dy)
        else:
            self.dpad_dir = (0, 0)

        # Auto-hide virtual cursor after 6s of pure D-Pad inactivity
        if self.mouse_visible and not self.mouse_active and not stick_moved and (now - self.mouse_last_move > 6.0):
            self.mouse_visible = False

    # -----------------------------------------------------------------------
    # Mouse & Virtual Cursor Interaction Handlers
    # -----------------------------------------------------------------------
    def _update_drag_hover(self, mx: float, my: float):
        """Find valid drop folder under cursor (Left Tree or Right Panel subfolder) & auto-expand tree."""
        self.drag_drop_dir = None
        self.drag_drop_label = ""
        drag_reals = [os.path.realpath(p) for p in self.drag_paths if os.path.exists(p)]

        def _is_valid_dest(dest: str) -> bool:
            if not dest or dest == VIRTUAL_THIS_PC or not os.path.isdir(dest):
                return False
            d_real = os.path.realpath(dest)
            for s_real in drag_reals:
                if os.path.isdir(s_real):
                    try:
                        if os.path.commonpath([s_real, d_real]) == s_real:
                            return False
                    except ValueError:
                        pass
            return True

        kind, payload = self._hit_test(int(mx), int(my))
        hovered_tree_key = None
        if kind in ("tree_row", "tree_chev") and 0 <= payload < len(self.tree_nodes):
            nd = self.tree_nodes[payload]
            if _is_valid_dest(nd["path"]):
                self.drag_drop_dir = nd["path"]
                self.drag_drop_label = nd["label"]
            if nd["expandable"] and not nd["expanded"]:
                hovered_tree_key = nd["key"]
        elif kind == "file_item":
            vis = self._visible_entries()
            if 0 <= payload < len(vis):
                ent = vis[payload]
                if ent["is_dir"] and _is_valid_dest(ent["path"]):
                    self.drag_drop_dir = ent["path"]
                    self.drag_drop_label = ent["name"]

        # Auto-expand collapsed Left Tree folder when hovering during drag (~0.75s)
        now = time.time()
        if hovered_tree_key:
            if hovered_tree_key != self.drag_hover_tree_key:
                self.drag_hover_tree_key = hovered_tree_key
                self.drag_hover_since = now
            elif now - self.drag_hover_since >= 0.75:
                self.tree_expanded.add(hovered_tree_key)
                self._rebuild_tree(keep_key=hovered_tree_key)
                self.drag_hover_tree_key = None
        else:
            self.drag_hover_tree_key = None

    def _on_mouse_move(self, mx: float, my: float):
        self.mouse_x = max(0.0, min(SCREEN_W - 1.0, float(mx)))
        self.mouse_y = max(0.0, min(SCREEN_H - 1.0, float(my)))
        self.mouse_active = True
        self.mouse_visible = True
        self.mouse_last_move = time.time()

        if self.dragging_splitter:
            self.TREE_W = max(140, min(330, int(self.mouse_x)))
            return

        if self.dragging_osk_splitter:
            self.osk_h = max(144, min(360, int(SCREEN_H - self.mouse_y)))
            if self.osk_return_modal == "text_view":
                self._ed_ensure_cursor_visible()
            return

        # ---- IMAGE EDITOR LIVE DRAG ACTIONS ----
        if self.modal == "img_edit":
            if self.ie_drawing and self.ie_tool == "pencil":
                fx, fy = self._ie_screen_to_img(self.mouse_x, self.mouse_y)
                lx, ly = self.ie_last_pt if self.ie_last_pt else (fx, fy)
                self.img_doc.draw_stroke(lx, ly, fx, fy, self.ie_color, self.ie_size, self.ie_aa)
                self.ie_last_pt = (fx, fy)
                return
            if self.ie_cropping and self.ie_tool == "crop" and self.ie_crop_anchor:
                fx, fy = self._ie_screen_to_img(self.mouse_x, self.mouse_y)
                ax, ay = self.ie_crop_anchor
                cx1 = max(0, min(self.img_doc.w, int(round(fx))))
                cy1 = max(0, min(self.img_doc.h, int(round(fy))))
                self.ie_crop = [ax, ay, cx1, cy1]
                return
            if self.ie_panning and self.ie_pan_start:
                sx0, sy0, px0, py0 = self.ie_pan_start
                self.ie_pan_x = px0 + (self.mouse_x - sx0)
                self.ie_pan_y = py0 + (self.mouse_y - sy0)
                return
            if self.ie_dragging_slider and self.ie_tool == "bc":
                self._ie_update_slider_from_x(self.ie_dragging_slider, self.mouse_x)
                return
            return

        # ---- FILE DRAG-AND-DROP (A + Left Stick or Mouse Drag) ----
        if self.modal is None and (self.drag_arm is not None or self.drag_active):
            if self.btn_held.get(BTN_X):
                self.drag_ask_menu = True
            if not self.drag_active and self.drag_arm is not None:
                dx = self.mouse_x - self.drag_arm["start_x"]
                dy = self.mouse_y - self.drag_arm["start_y"]
                if dx * dx + dy * dy >= 49.0:  # 7 px drag threshold
                    self.drag_active = True
                    self.drag_paths = list(self.drag_arm["paths"])
                    if self.drag_arm.get("ask_menu") or self.btn_held.get(BTN_X):
                        self.drag_ask_menu = True
            if self.drag_active:
                self._update_drag_hover(self.mouse_x, self.mouse_y)
            return

        # Keep modal hover focus in sync with cursor
        if self.modal == "menu":
            for x1, y1, x2, y2, kind, payload in reversed(self.ui_hits):
                if kind == "menu_item" and x1 <= self.mouse_x < x2 and y1 <= self.mouse_y < y2:
                    self.menu_idx = payload
                    break
        elif self.modal == "osk":
            for x1, y1, x2, y2, kind, payload in reversed(self.ui_hits):
                if kind == "osk_key" and x1 <= self.mouse_x < x2 and y1 <= self.mouse_y < y2:
                    self.osk_row, self.osk_col = payload
                    break
        elif self.modal == "confirm":
            for x1, y1, x2, y2, kind, payload in reversed(self.ui_hits):
                if kind == "confirm_btn" and x1 <= self.mouse_x < x2 and y1 <= self.mouse_y < y2:
                    self.confirm_yes_sel = bool(payload)
                    break

    def _ie_update_slider_from_x(self, which: str, sx: float):
        # Slider track x=222..450 (width 228)
        frac = max(0.0, min(1.0, (sx - 222.0) / 228.0))
        val = int(round(frac * 200.0 - 100.0))
        if which == "bright":
            if val != self.ie_bright:
                self.ie_bright = val
                self.img_doc.update_bc_preview(self.ie_bright, self.ie_contrast)
        elif which == "contrast":
            if val != self.ie_contrast:
                self.ie_contrast = val
                self.img_doc.update_bc_preview(self.ie_bright, self.ie_contrast)

    def _on_mouse_up(self, mbtn: int, mx: int, my: int):
        if mbtn == 1 and self.dragging_splitter:
            self.dragging_splitter = False
            self._save_state()
            return
        if mbtn == 1 and self.dragging_osk_splitter:
            self.dragging_osk_splitter = False
            self._save_state()
            return

        if self.modal == "img_edit":
            self.ie_drawing = False
            self.ie_last_pt = None
            self.ie_cropping = False
            self.ie_crop_anchor = None
            self.ie_panning = False
            self.ie_pan_start = None
            self.ie_dragging_slider = None
            return

        # Complete Drag-and-Drop or single-tap A selection!
        if self.drag_active:
            paths = list(self.drag_paths)
            dest = self.drag_drop_dir
            dest_lbl = self.drag_drop_label or (os.path.basename(dest.rstrip("/")) if dest else "")
            ask_menu = bool(self.drag_ask_menu or self.btn_held.get(BTN_X) or mbtn == 3)
            self.drag_active = False
            self.drag_arm = None
            self.drag_paths = []
            self.drag_ask_menu = False
            self.drag_drop_dir = None
            self.drag_drop_label = ""
            self.drag_hover_tree_key = None

            if dest and paths:
                if ask_menu:
                    # A+X drag (or Mouse Right-Drag) -> Context Menu (Copy Here / Move Here / Cancel)
                    n_it = len(paths)
                    cnt = f"{n_it} items" if n_it > 1 else os.path.basename(paths[0].rstrip("/"))
                    self.pending_drop = (paths, dest)
                    self.menu_items = [
                        ("drop_copy", f"Copy Here -> {dest_lbl} ({cnt})"),
                        ("drop_move", f"Move Here -> {dest_lbl} ({cnt})"),
                        ("drop_cancel", "Cancel Drop"),
                    ]
                    self.menu_idx = 0
                    self.menu_return_modal = None
                    self.modal = "menu"
                else:
                    # Default drag into folder -> COPY!
                    self.do_transfer_to(paths, dest, mode="copy")
            return

        if self.drag_arm is not None:
            arm = self.drag_arm
            self.drag_arm = None
            self.drag_ask_menu = False
            if arm["mbtn"] == 3:
                self.open_context_menu()
            else:
                # Normal tap (A to select; double-tap A to open!)
                ent = arm["ent"]
                if self._is_double_click(("file", ent["path"])):
                    self.open_entry(ent)

    def _on_mouse_wheel(self, wy: int):
        """Scroll whichever pane or viewer the mouse cursor is hovering over (wy > 0 = up)."""
        if self.modal == "progress":
            return
        if self.modal == "text_view":
            max_sc = max(0, len(self.ed_vis_rows) - self._ed_vis_height())
            self.tv_scroll = max(0, min(max_sc, self.tv_scroll - wy * 3))
            return
        if self.modal == "img_view":
            self.iv_zoom = max(0.5, min(3.0, self.iv_zoom + wy * 0.2))
            return
        if self.modal == "img_edit":
            if wy > 0:
                self.ie_zoom = min(8.0, round(self.ie_zoom * 1.2, 2))
            else:
                self.ie_zoom = max(0.25, round(self.ie_zoom / 1.2, 2))
            return
        if self.modal == "menu" and self.menu_items:
            self.menu_idx = max(0, min(len(self.menu_items) - 1, self.menu_idx - wy))
            return
        if self.modal == "help":
            rows_n = len(HELP_TABS[self.help_tab][1])
            self.help_scroll = max(0, min(max(0, rows_n - 11), self.help_scroll - wy))
            return
        if self.modal is not None:
            return

        over_tree = (self.mouse_visible and self.mouse_x < self.TREE_W) or (
            not self.mouse_visible and self.focus_pane == "tree"
        )
        if over_tree:
            vis = max(1, (self.STATUS_Y - self.TOP_Y - 6) // 24)
            max_sc = max(0, len(self.tree_nodes) - vis)
            self.tree_scroll = max(0, min(max_sc, self.tree_scroll - wy * 2))
        else:
            items = self._visible_entries()
            cols, vis = self._file_view_metrics()
            tot_rows = (len(items) + cols - 1) // cols
            max_sc = max(0, tot_rows - vis)
            self.file_scroll = max(0, min(max_sc, self.file_scroll - wy * 2))

    def _hit_test(self, mx: int, my: int):
        for x1, y1, x2, y2, kind, payload in reversed(self.ui_hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                return kind, payload
        return None, None

    def _is_double_click(self, key) -> bool:
        now = time.time()
        is_dbl = (self.last_click_key == key and (now - self.last_click_time) <= 0.45)
        if is_dbl:
            self.last_click_key = None
            self.last_click_time = 0.0
        else:
            self.last_click_key = key
            self.last_click_time = now
        return is_dbl

    def _on_mouse_down(self, mbtn: int, mx: int, my: int):
        # Hardware Mouse Back/Forward side buttons (X1=4, X2=5)
        if mbtn == 4 and self.modal is None:
            self.navigate_back()
            return
        if mbtn == 5 and self.modal is None:
            self.navigate_forward()
            return

        if self.modal == "progress":
            return

        kind, payload = self._hit_test(mx, my)

        # ---- MODAL CLICK HANDLING ----
        if self.modal == "menu":
            if kind == "menu_item":
                self.menu_idx = payload
                if mbtn == 1:
                    self.exec_menu_action(self.menu_items[self.menu_idx][0])
            elif kind != "menu_box":
                self.modal = self.menu_return_modal
                self.menu_return_modal = None
            return

        if self.modal == "confirm":
            if kind == "confirm_btn":
                self.confirm_yes_sel = bool(payload)
                cb = self.confirm_callback if self.confirm_yes_sel else None
                ret_m = self.confirm_return_modal
                self.confirm_return_modal = None
                self.modal = None if cb else ret_m
                if cb:
                    cb()
            elif kind != "confirm_box":
                self.modal = self.confirm_return_modal
                self.confirm_return_modal = None
            return

        if self.modal == "properties":
            if kind in ("prop_close", None) or kind != "prop_box":
                self.modal = None
            return

        if self.modal == "help":
            if kind == "help_tab" and mbtn == 1:
                self.help_tab = payload
                self.help_scroll = 0
            elif kind in ("help_close", "win_close") or kind != "help_box":
                self.modal = self.help_return_modal
                self.help_return_modal = None
            return

        if self.modal == "osk":
            if kind == "osk_splitter" and mbtn == 1:
                self.dragging_osk_splitter = True
            elif kind == "osk_key":
                self.osk_row, self.osk_col = payload
                self.on_button(BTN_A)
            elif kind in ("osk_close", "win_close"):
                self.dragging_osk_splitter = False
                self.osk_inline = False
                self.modal = self.osk_return_modal
                self.osk_return_modal = None
            elif self.osk_inline:
                # Allow clicking directly into live code lines, fold chevrons, and toolbar while inline keyboard is open!
                if kind == "ed_line" and mbtn == 1:
                    li = payload
                    if 0 <= li < len(self.tv_lines):
                        self.ed_cur_line = li
                        col = self.tv_hscroll + max(0, int((mx - 56 + self.mono_cw // 2) // max(5, self.mono_cw)))
                        self.ed_cur_col = max(0, min(len(self.tv_lines[li]), col))
                        self._ed_ensure_cursor_visible()
                elif kind == "ed_fold" and mbtn == 1:
                    self._ed_toggle_fold(payload)
                elif kind == "ed_btn" and mbtn == 1:
                    if payload == "save":
                        self._ed_save()
                    elif payload == "undo":
                        self._ed_undo()
                    elif payload == "fmt":
                        self._ed_format_json()
                    elif payload == "ins":
                        self._ed_insert_line_below()
                    elif payload == "fold":
                        self._ed_toggle_fold()
                    elif payload == "fold_all":
                        if self.ed_folded:
                            self._ed_unfold_all()
                        else:
                            self._ed_fold_all()
                    elif payload == "menu":
                        self.osk_inline = False
                        self._ed_open_menu()
                elif kind == "tv_close":
                    self.osk_inline = False
                    self.modal = "text_view"
                    self._ed_request_close()
            elif kind != "osk_box" and self.osk_return_modal is None:
                self.dragging_osk_splitter = False
                self.modal = None
            return

        if self.modal == "text_view":
            if kind in ("tv_close", "win_close"):
                self._ed_request_close()
            elif kind == "ed_btn" and mbtn == 1:
                if payload == "save":
                    self._ed_save()
                elif payload == "edit":
                    self._ed_edit_current_line()
                elif payload == "ins":
                    self._ed_insert_line_below()
                elif payload == "del":
                    self._ed_delete_line()
                elif payload == "fold":
                    self._ed_toggle_fold()
                elif payload == "fold_all":
                    if self.ed_folded:
                        self._ed_unfold_all()
                    else:
                        self._ed_fold_all()
                elif payload == "fmt":
                    self._ed_format_json()
                elif payload == "undo":
                    self._ed_undo()
                elif payload == "menu":
                    self._ed_open_menu()
            elif kind == "ed_fold" and mbtn == 1:
                self._ed_toggle_fold(payload)
            elif kind == "ed_line":
                li = payload
                if 0 <= li < len(self.tv_lines):
                    self.ed_cur_line = li
                    col = self.tv_hscroll + max(0, int((mx - 56 + self.mono_cw // 2) // max(5, self.mono_cw)))
                    self.ed_cur_col = max(0, min(len(self.tv_lines[li]), col))
                    if mbtn == 3:
                        self._ed_open_menu()
                    elif mbtn == 1 and self._is_double_click(("ed_line", li)):
                        self._ed_edit_current_line()
            elif mbtn == 3:
                self._ed_open_menu()
            return

        if self.modal == "img_view":
            if kind == "iv_edit" and mbtn == 1 and self.iv_paths:
                self.open_image_editor(self.iv_paths[self.iv_idx])
            elif kind in ("iv_close", "win_close") or mbtn == 3:
                self.on_button(BTN_B)
            elif mbtn == 1 and my > 52 and my < SCREEN_H - 22 and len(self.iv_paths) > 1:
                if mx < SCREEN_W // 2:
                    self._load_image_viewer_idx(self.iv_idx - 1)
                else:
                    self._load_image_viewer_idx(self.iv_idx + 1)
            return

        if self.modal == "img_edit":
            if kind in ("ie_close", "win_close"):
                self._ie_request_close()
            elif mbtn == 3:
                self._ie_open_menu()
            elif kind == "ie_top" and mbtn == 1:
                if payload == "open":
                    self._ie_open_picker()
                elif payload == "save":
                    self._ie_save()
                elif payload == "save_as":
                    self._ie_save_as()
                elif payload == "undo":
                    if self.img_doc.undo():
                        self.show_toast("Undo applied", 1.2)
                elif payload == "zoom":
                    z_steps = [0.5, 1.0, 1.5, 2.0, 4.0]
                    nxt = next((z for z in z_steps if z > self.ie_zoom + 0.05), z_steps[0])
                    self.ie_zoom = nxt
                    if nxt == 1.0:
                        self.ie_pan_x = 0.0
                        self.ie_pan_y = 0.0
                elif payload == "menu":
                    self._ie_open_menu()
            elif kind == "ie_tool" and mbtn == 1:
                self._ie_set_tool(payload)
            elif kind == "ie_aa" and mbtn == 1:
                self.ie_aa = not self.ie_aa
            elif kind == "ie_size" and mbtn == 1:
                self.ie_size = max(1, min(32, self.ie_size + payload))
            elif kind == "ie_color" and mbtn == 1:
                self.ie_color = payload
                if self.ie_tool in ("pick", "pan"):
                    self._ie_set_tool("pencil")
            elif kind == "ie_crop_act" and mbtn == 1:
                if payload == "apply":
                    self._ie_apply_crop()
                elif payload == "reset":
                    self._ie_reset_crop()
                elif payload == "cancel":
                    self._ie_set_tool("pencil")
            elif kind == "ie_res_act" and mbtn == 1:
                if payload == "w":
                    self._ie_edit_resize_dim("w")
                elif payload == "h":
                    self._ie_edit_resize_dim("h")
                elif payload == "lock":
                    self.ie_res_lock = not self.ie_res_lock
                elif payload == "p50":
                    self._ie_scale_preset(0.5)
                elif payload == "p75":
                    self._ie_scale_preset(0.75)
                elif payload == "p150":
                    self._ie_scale_preset(1.5)
                elif payload == "p200":
                    self._ie_scale_preset(2.0)
                elif payload == "p640":
                    self._ie_scale_preset(exact=(640, 480))
                elif payload == "p320":
                    self._ie_scale_preset(exact=(320, 240))
                elif payload == "apply":
                    self._ie_apply_resize()
                elif payload == "cancel":
                    self._ie_set_tool("pencil")
            elif kind == "ie_bc_slider" and mbtn == 1:
                self.ie_dragging_slider = payload
                self._ie_update_slider_from_x(payload, mx)
            elif kind == "ie_bc_act" and mbtn == 1:
                if payload == "reset":
                    self.ie_bright = 0
                    self.ie_contrast = 0
                    self.img_doc.update_bc_preview(0, 0)
                elif payload == "apply":
                    if self.img_doc.commit_bc_preview(self.ie_bright, self.ie_contrast):
                        self.show_toast("Brightness & Contrast applied", 1.6)
                    self.ie_bright = 0
                    self.ie_contrast = 0
                    self.ie_tool = "pencil"
                elif payload == "cancel":
                    self._ie_set_tool("pencil")
            elif kind == "ie_canvas" and mbtn == 1:
                if self.ie_tool == "pencil":
                    self.img_doc.push_undo()
                    fx, fy = self._ie_screen_to_img(mx, my)
                    self.img_doc.draw_stroke(fx, fy, fx, fy, self.ie_color, self.ie_size, self.ie_aa)
                    self.ie_drawing = True
                    self.ie_last_pt = (fx, fy)
                elif self.ie_tool == "pick":
                    fx, fy = self._ie_screen_to_img(mx, my)
                    picked = self.img_doc.pick_color(int(fx), int(fy))
                    if picked:
                        self.ie_color = picked
                        self.show_toast(f"Picked RGB{picked}", 1.4)
                        self._ie_set_tool("pencil")
                elif self.ie_tool == "crop":
                    fx, fy = self._ie_screen_to_img(mx, my)
                    ax = max(0, min(self.img_doc.w, int(round(fx))))
                    ay = max(0, min(self.img_doc.h, int(round(fy))))
                    self.ie_crop = [ax, ay, ax, ay]
                    self.ie_crop_anchor = (ax, ay)
                    self.ie_cropping = True
                elif self.ie_tool == "pan":
                    self.ie_panning = True
                    self.ie_pan_start = (mx, my, self.ie_pan_x, self.ie_pan_y)
            return

        # ---- MAIN EXPLORER CLICKS ----
        if kind == "win_close" and mbtn == 1:
            self.running = False
            return

        if kind == "splitter" and mbtn == 1:
            self.dragging_splitter = True
            return

        if kind == "ribbon" and mbtn in (1, 3):
            cmd_id = payload
            if cmd_id == "new":
                self.exec_menu_action("new_folder")
            elif cmd_id == "cut":
                self.exec_menu_action("cut")
            elif cmd_id == "copy":
                self.exec_menu_action("copy")
            elif cmd_id == "paste":
                if self.clipboard:
                    self.do_paste()
                else:
                    self.show_toast("Clipboard is empty", 1.3)
            elif cmd_id == "rename":
                self.exec_menu_action("rename")
            elif cmd_id == "delete":
                self.exec_menu_action("delete")
            elif cmd_id == "sort":
                if mbtn == 3:
                    self.sort_desc = not self.sort_desc
                    self._save_state()
                    if self.current_path != VIRTUAL_THIS_PC:
                        self.entries = self._sort_entries(self.entries)
                    self.show_toast(f"Sort: {'Desc' if self.sort_desc else 'Asc'}", 1.3)
                else:
                    self.exec_menu_action("sort")
            elif cmd_id == "view":
                self.exec_menu_action("view")
            elif cmd_id == "help":
                self.open_help(tab=0, return_modal=None)
            elif cmd_id == "menu":
                self.open_context_menu()
            return

        if kind == "nav_back" and mbtn == 1:
            self.navigate_back()
            return
        if kind == "nav_fwd" and mbtn == 1:
            self.navigate_forward()
            return
        if kind == "nav_up" and mbtn == 1:
            self.navigate_up()
            return
        if kind == "crumb" and mbtn == 1:
            if payload and payload != self.current_path:
                self._load_directory(payload, push_history=True, sync_tree=True)
            return
        if kind == "filter":
            if mbtn == 3 and self.search_filter:
                self.search_filter = ""
                self._ensure_file_visible()
                self.show_toast("Filter cleared", 1.2)
            elif mbtn == 1:
                self.exec_menu_action("search")
            return

        if kind == "col_sort" and mbtn == 1:
            target_idx = payload
            if self.sort_idx == target_idx:
                self.sort_desc = not self.sort_desc
            else:
                self.sort_idx = target_idx
                self.sort_desc = False
            self._save_state()
            if self.current_path != VIRTUAL_THIS_PC:
                self.entries = self._sort_entries(self.entries)
            self.show_toast(
                f"Sorted by {SORT_MODES[self.sort_idx][1]} ({'Desc' if self.sort_desc else 'Asc'})", 1.3
            )
            return

        if kind == "tree_chev" and mbtn == 1:
            idx = payload
            if 0 <= idx < len(self.tree_nodes):
                self.focus_pane = "tree"
                self.tree_sel = idx
                nd = self.tree_nodes[idx]
                if nd["expandable"]:
                    if nd["expanded"]:
                        self.tree_expanded.discard(nd["key"])
                    else:
                        self.tree_expanded.add(nd["key"])
                    self._rebuild_tree(keep_key=nd["key"])
            return

        if kind == "tree_row":
            idx = payload
            if 0 <= idx < len(self.tree_nodes):
                self.focus_pane = "tree"
                self.tree_sel = idx
                nd = self.tree_nodes[idx]
                if mbtn == 3:
                    if nd["path"]:
                        self._load_directory(nd["path"], push_history=True, sync_tree=False)
                    self.open_context_menu()
                    return
                if nd["path"]:
                    self._load_directory(nd["path"], push_history=True, sync_tree=False)
                if self._is_double_click(("tree", nd["key"])) and nd["expandable"]:
                    if nd["expanded"]:
                        self.tree_expanded.discard(nd["key"])
                    else:
                        self.tree_expanded.add(nd["key"])
                    self._rebuild_tree(keep_key=nd["key"])
            return

        if kind == "file_check" and mbtn == 1:
            idx = payload
            vis = self._visible_entries()
            if 0 <= idx < len(vis) and self.current_path != VIRTUAL_THIS_PC:
                self.focus_pane = "files"
                self.file_sel = idx
                p = vis[idx]["path"]
                if p in self.selected_paths:
                    self.selected_paths.remove(p)
                else:
                    self.selected_paths.add(p)
            return

        if kind == "file_item":
            idx = payload
            vis = self._visible_entries()
            if 0 <= idx < len(vis):
                self.focus_pane = "files"
                self.file_sel = idx
                ent = vis[idx]
                if mbtn == 2 and self.current_path != VIRTUAL_THIS_PC:
                    p = ent["path"]
                    if p in self.selected_paths:
                        self.selected_paths.remove(p)
                    else:
                        self.selected_paths.add(p)
                    return
                if self.current_path != VIRTUAL_THIS_PC and mbtn in (1, 3):
                    # Arm drag-and-drop (A + Left Stick = Copy, A + X + Left Stick or Right-Drag = Menu)
                    drag_paths = (
                        sorted(self.selected_paths)
                        if ent["path"] in self.selected_paths
                        else [ent["path"]]
                    )
                    self.drag_arm = {
                        "paths": drag_paths,
                        "start_x": mx,
                        "start_y": my,
                        "idx": idx,
                        "ent": ent,
                        "mbtn": mbtn,
                        "ask_menu": bool(mbtn == 3 or self.btn_held.get(BTN_X)),
                    }
                    self.drag_ask_menu = self.drag_arm["ask_menu"]
                    return
                if mbtn == 3:
                    self.open_context_menu()
                    return
                if self._is_double_click(("file", ent["path"])):
                    self.open_entry(ent)
            return

        # Right-click on empty pane space -> Context Menu; Left-click focuses pane
        if my >= self.TOP_Y and my < self.STATUS_Y:
            if mx < self.TREE_W:
                self.focus_pane = "tree"
            else:
                self.focus_pane = "files"
                if mbtn == 1:
                    self.selected_paths.clear()
            if mbtn == 3:
                self.open_context_menu()

