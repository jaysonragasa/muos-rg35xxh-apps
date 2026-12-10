#!/usr/bin/env python3
"""Code Editor & Image Viewer/Editor Controllers + Views (SRP)."""

import ctypes
import json
import os
import time

import code_editor as ce
import image_editor as ie
from explorer.constants import *  # noqa: F401,F403
from explorer.fs_ops import fmt_size
from explorer.sdl_gfx import sdl, img, gfx, SDL_Rect


class EditorControllerMixin:
    """Inline syntax-colored Code Editor with fold/unfold, undo, JSON format & view."""

    def open_text_viewer(self, path: str):
        """Open file in the built-in Code & Text Editor (with syntax colorization & folding)."""
        try:
            with open(path, "rb") as f:
                raw = f.read(512 * 1024)
            text = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\t", "    ")
            lines = text.split("\n")[:10000]
            if not lines:
                lines = [""]
            # Strip single trailing blank line from POSIX newline so saving doesn't grow lines
            if len(lines) > 1 and lines[-1] == "":
                lines.pop()
            self.ed_path = path
            self.ed_lang = ce.detect_language(path)
            self.tv_lines = lines
            self.tv_title = os.path.basename(path)
            self.tv_scroll = 0
            self.tv_hscroll = 0
            self.ed_dirty = False
            self.ed_cur_line = 0
            self.ed_cur_col = 0
            self.ed_folded = set()
            self.ed_undo = []
            self.ed_error_line = -1
            self.ed_error_msg = ""
            self._ed_rebuild_analysis()
            sdl.SDL_StartTextInput()
            self.modal = "text_view"
        except Exception as exc:
            self.show_toast(f"Cannot read file: {exc}", 2.0)

    # -----------------------------------------------------------------------
    # Code Editor Engine (Syntax Highlighting, Folding, Editing, Saving)
    # -----------------------------------------------------------------------
    def _ed_vis_height(self) -> int:
        bottom_y = (SCREEN_H - self.osk_h) if (self.modal == "osk" and self.osk_return_modal == "text_view") else self.STATUS_Y
        return max(1, (bottom_y - 58) // 16)

    def _ed_rebuild_analysis(self):
        if not self.tv_lines:
            self.tv_lines = [""]
        self.ed_cur_line = max(0, min(len(self.tv_lines) - 1, self.ed_cur_line))
        self.ed_cur_col = max(0, min(len(self.tv_lines[self.ed_cur_line]), self.ed_cur_col))
        self.ed_tokens = ce.tokenize_all_lines(self.tv_lines, self.ed_lang)
        self.ed_folds = ce.compute_fold_ranges(self.tv_lines, self.ed_lang)
        self.ed_folded = {st for st in self.ed_folded if st in self.ed_folds}
        self.ed_vis_rows = ce.build_visible_rows(len(self.tv_lines), self.ed_folds, self.ed_folded)
        self._ed_ensure_cursor_visible()

    def _ed_cursor_vis_index(self) -> int:
        for i, (li, _) in enumerate(self.ed_vis_rows):
            if li == self.ed_cur_line:
                return i
            if li > self.ed_cur_line:
                return max(0, i - 1)
        return max(0, len(self.ed_vis_rows) - 1)

    def _ed_ensure_cursor_visible(self):
        vis_h = self._ed_vis_height()
        vidx = self._ed_cursor_vis_index()
        if self.ed_vis_rows and self.ed_vis_rows[vidx][0] != self.ed_cur_line:
            self.ed_cur_line = self.ed_vis_rows[vidx][0]
            self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[self.ed_cur_line]))
        if vidx < self.tv_scroll:
            self.tv_scroll = vidx
        elif vidx >= self.tv_scroll + vis_h:
            self.tv_scroll = vidx - vis_h + 1
        max_sc = max(0, len(self.ed_vis_rows) - vis_h)
        self.tv_scroll = max(0, min(max_sc, self.tv_scroll))
        vis_cols = max(20, (SCREEN_W - 68) // max(5, self.mono_cw))
        if self.ed_cur_col < self.tv_hscroll:
            self.tv_hscroll = self.ed_cur_col
        elif self.ed_cur_col >= self.tv_hscroll + vis_cols - 2:
            self.tv_hscroll = max(0, self.ed_cur_col - vis_cols + 4)

    def _ed_push_undo(self):
        self.ed_undo.append((list(self.tv_lines), self.ed_cur_line, self.ed_cur_col))
        if len(self.ed_undo) > 40:
            self.ed_undo.pop(0)

    def _ed_undo(self):
        if not self.ed_undo:
            self.show_toast("Nothing to undo", 1.2)
            return
        lines, cl, cc = self.ed_undo.pop()
        self.tv_lines = lines
        self.ed_cur_line = cl
        self.ed_cur_col = cc
        self.ed_dirty = True
        self.ed_error_line = -1
        self.ed_error_msg = ""
        self._ed_rebuild_analysis()
        self.show_toast("Undo applied", 1.2)

    def _ed_toggle_fold(self, line_idx: int = None):
        target = line_idx if line_idx is not None else ce.find_enclosing_fold(self.ed_cur_line, self.ed_folds)
        if target < 0 or target not in self.ed_folds:
            self.show_toast("No foldable block here", 1.2)
            return
        if target in self.ed_folded:
            self.ed_folded.remove(target)
        else:
            self.ed_folded.add(target)
            if target < self.ed_cur_line <= self.ed_folds[target]:
                self.ed_cur_line = target
                self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[target]))
        self.ed_vis_rows = ce.build_visible_rows(len(self.tv_lines), self.ed_folds, self.ed_folded)
        self._ed_ensure_cursor_visible()

    def _ed_fold_all(self):
        if not self.ed_folds:
            self.show_toast("No foldable blocks", 1.2)
            return
        # Fold top-level & nested blocks cleanly
        self.ed_folded = set(self.ed_folds.keys())
        self.ed_vis_rows = ce.build_visible_rows(len(self.tv_lines), self.ed_folds, self.ed_folded)
        if self.ed_vis_rows:
            self.ed_cur_line = self.ed_vis_rows[min(self._ed_cursor_vis_index(), len(self.ed_vis_rows) - 1)][0]
        self._ed_ensure_cursor_visible()
        self.show_toast(f"Folded {len(self.ed_folded)} block(s)", 1.3)

    def _ed_unfold_all(self):
        if not self.ed_folded:
            self.show_toast("All blocks already unfolded", 1.2)
            return
        self.ed_folded.clear()
        self.ed_vis_rows = ce.build_visible_rows(len(self.tv_lines), self.ed_folds, self.ed_folded)
        self._ed_ensure_cursor_visible()
        self.show_toast("Unfolded all blocks", 1.3)

    def _ed_edit_current_line(self):
        """Open bottom docked keyboard for direct inline editing at the live editor caret."""
        self.open_osk(
            f"Ln {self.ed_cur_line + 1}",
            "",
            None,
            max_len=240,
            return_modal="text_view",
            inline=True,
        )

    def _ed_auto_indent_for(self, line: str) -> str:
        lead = len(line) - len(line.lstrip(" "))
        base = " " * lead
        st = line.rstrip()
        step = "  " if self.ed_lang == "json" else "    "
        if st.endswith((":", "{", "[", "(")):
            return base + step
        return base

    def _ed_insert_line_below(self):
        self._ed_push_undo()
        indent = self._ed_auto_indent_for(self.tv_lines[self.ed_cur_line])
        ins_at = self.ed_cur_line + 1
        # If current line is folded, unfold so the new line is visible
        self.ed_folded.discard(self.ed_cur_line)
        self.tv_lines.insert(ins_at, indent)
        self.ed_cur_line = ins_at
        self.ed_cur_col = len(indent)
        self.ed_dirty = True
        self.ed_error_line = -1
        self.ed_error_msg = ""
        self._ed_rebuild_analysis()

    def _ed_duplicate_line(self):
        self._ed_push_undo()
        line = self.tv_lines[self.ed_cur_line]
        self.tv_lines.insert(self.ed_cur_line + 1, line)
        self.ed_cur_line += 1
        self.ed_dirty = True
        self._ed_rebuild_analysis()
        self.show_toast("Duplicated line", 1.1)

    def _ed_delete_line(self):
        self._ed_push_undo()
        if len(self.tv_lines) == 1:
            self.tv_lines[0] = ""
            self.ed_cur_col = 0
        else:
            del self.tv_lines[self.ed_cur_line]
            self.ed_cur_line = min(self.ed_cur_line, len(self.tv_lines) - 1)
            self.ed_cur_col = min(self.ed_cur_col, len(self.tv_lines[self.ed_cur_line]))
        self.ed_dirty = True
        self.ed_error_line = -1
        self.ed_error_msg = ""
        self._ed_rebuild_analysis()

    def _ed_indent_line(self, delta: int):
        step = 2 if self.ed_lang == "json" else 4
        ln = self.tv_lines[self.ed_cur_line]
        self._ed_push_undo()
        if delta > 0:
            self.tv_lines[self.ed_cur_line] = (" " * step) + ln
            self.ed_cur_col += step
        else:
            rem = min(step, len(ln) - len(ln.lstrip(" ")))
            if rem > 0:
                self.tv_lines[self.ed_cur_line] = ln[rem:]
                self.ed_cur_col = max(0, self.ed_cur_col - rem)
        self.ed_dirty = True
        self._ed_rebuild_analysis()

    def _ed_format_json(self):
        ok, new_lines, msg, err_line = ce.format_and_validate_json(self.tv_lines)
        if ok:
            if new_lines != self.tv_lines:
                self._ed_push_undo()
                self.tv_lines = new_lines
                self.ed_dirty = True
            self.ed_error_line = -1
            self.ed_error_msg = ""
            self._ed_rebuild_analysis()
            self.show_toast(msg, 1.8)
        else:
            self.ed_error_line = err_line
            self.ed_error_msg = msg
            if 0 <= err_line < len(self.tv_lines):
                # Unfold any block hiding the error line
                self.ed_folded = {
                    st for st in self.ed_folded
                    if not (st < err_line <= self.ed_folds.get(st, -1))
                }
                self.ed_cur_line = err_line
                self.ed_cur_col = 0
                self._ed_rebuild_analysis()
            self.show_toast(msg, 3.0)

    def _ed_save(self) -> bool:
        if not self.ed_path:
            return False
        warn = ""
        if self.ed_lang == "json":
            ok, _, msg, err_line = ce.format_and_validate_json(self.tv_lines)
            if not ok:
                self.ed_error_line = err_line
                self.ed_error_msg = msg
                warn = f" (Warning: {msg})"
            else:
                self.ed_error_line = -1
                self.ed_error_msg = ""
        content = "\n".join(self.tv_lines) + "\n"
        try:
            tmp = self.ed_path + ".fe_tmp"
            try:
                with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)
                os.replace(tmp, self.ed_path)
            except OSError:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                with open(self.ed_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)
            self.ed_dirty = False
            self._load_directory(self.current_path, push_history=False, sync_tree=False, keep_sel_name=self.tv_title)
            self.show_toast(f"Saved {self.tv_title}{warn}", 2.2 if not warn else 3.2)
            return True
        except OSError as exc:
            self.show_toast(f"Save failed: {exc}", 2.5)
            return False

    def _ed_close_now(self):
        sdl.SDL_StopTextInput()
        self.ed_dirty = False
        self.modal = None

    def _ed_request_close(self):
        if self.ed_dirty:
            self.open_confirm(
                "Unsaved Changes",
                [f"Discard unsaved edits to \"{self.tv_title}\"?", "Press Confirm to discard or Cancel to keep editing."],
                self._ed_close_now,
                return_modal="text_view",
            )
        else:
            self._ed_close_now()

    def _ed_open_menu(self):
        items = [
            ("ed_save", f"Save File{' *' if self.ed_dirty else ''}"),
            ("ed_edit_line", f"Edit Line {self.ed_cur_line + 1} (OSK)"),
            ("ed_ins_line", "Insert Line Below"),
            ("ed_dup_line", "Duplicate Current Line"),
            ("ed_del_line", "Delete Current Line"),
            ("ed_indent", "Indent Line (+)"),
            ("ed_dedent", "Dedent Line (-)"),
            ("ed_fold_toggle", "Fold / Unfold Block Here"),
            ("ed_fold_all", "Fold All Blocks"),
            ("ed_unfold_all", "Unfold All Blocks"),
        ]
        if self.ed_lang == "json":
            items.append(("ed_fmt_json", "Format & Validate JSON"))
        if self.ed_undo:
            items.append(("ed_undo", f"Undo ({len(self.ed_undo)} steps)"))
        items.append(("ed_help", "Help / Code Editor Guide"))
        items.append(("ed_close", "Close Editor"))
        self.menu_items = items
        self.menu_idx = 0
        self.menu_return_modal = "text_view"
        self.modal = "menu"

    def _ed_handle_text_input(self, txt: str):
        if not txt:
            return
        self._ed_push_undo()
        ln = self.tv_lines[self.ed_cur_line]
        self.tv_lines[self.ed_cur_line] = ln[:self.ed_cur_col] + txt + ln[self.ed_cur_col:]
        self.ed_cur_col += len(txt)
        self.ed_dirty = True
        self.ed_error_line = -1
        self.ed_error_msg = ""
        self._ed_rebuild_analysis()

    def _ed_handle_key(self, sym: int, mod: int):
        ctrl = bool(mod & 0x00C0)
        if ctrl:
            if sym == ord("s"):
                self._ed_save()
                return
            if sym == ord("z"):
                self._ed_undo()
                return
            if sym == ord("f"):
                self._ed_toggle_fold()
                return
            if sym == ord("j") and self.ed_lang == "json":
                self._ed_format_json()
                return

        if sym == 27:  # ESC
            self._ed_request_close()
        elif sym == 1073741906:  # Up
            self.on_dpad(0, -1)
        elif sym == 1073741905:  # Down
            self.on_dpad(0, 1)
        elif sym == 1073741904:  # Left
            if self.ed_cur_col > 0:
                self.ed_cur_col -= 1
            elif self.ed_cur_line > 0:
                self.on_dpad(0, -1)
                self.ed_cur_col = len(self.tv_lines[self.ed_cur_line])
            self._ed_ensure_cursor_visible()
        elif sym == 1073741903:  # Right
            if self.ed_cur_col < len(self.tv_lines[self.ed_cur_line]):
                self.ed_cur_col += 1
            elif self.ed_cur_line + 1 < len(self.tv_lines):
                self.on_dpad(0, 1)
                self.ed_cur_col = 0
            self._ed_ensure_cursor_visible()
        elif sym == 1073741898:  # Home
            self.ed_cur_col = 0
            self._ed_ensure_cursor_visible()
        elif sym == 1073741901:  # End
            self.ed_cur_col = len(self.tv_lines[self.ed_cur_line])
            self._ed_ensure_cursor_visible()
        elif sym == 1073741899:  # PageUp
            self.on_button(BTN_L2)
        elif sym == 1073741902:  # PageDown
            self.on_button(BTN_R2)
        elif sym == 13:  # Enter -> split line with auto-indent
            self._ed_push_undo()
            ln = self.tv_lines[self.ed_cur_line]
            left, right = ln[:self.ed_cur_col], ln[self.ed_cur_col:]
            indent = self._ed_auto_indent_for(left)
            self.tv_lines[self.ed_cur_line] = left
            self.ed_folded.discard(self.ed_cur_line)
            self.tv_lines.insert(self.ed_cur_line + 1, indent + right.lstrip(" "))
            self.ed_cur_line += 1
            self.ed_cur_col = len(indent)
            self.ed_dirty = True
            self._ed_rebuild_analysis()
        elif sym == 8:  # Backspace
            self._ed_push_undo()
            ln = self.tv_lines[self.ed_cur_line]
            if self.ed_cur_col > 0:
                self.tv_lines[self.ed_cur_line] = ln[:self.ed_cur_col - 1] + ln[self.ed_cur_col:]
                self.ed_cur_col -= 1
                self.ed_dirty = True
                self._ed_rebuild_analysis()
            elif self.ed_cur_line > 0:
                prev_len = len(self.tv_lines[self.ed_cur_line - 1])
                self.tv_lines[self.ed_cur_line - 1] += ln
                del self.tv_lines[self.ed_cur_line]
                self.ed_cur_line -= 1
                self.ed_cur_col = prev_len
                self.ed_dirty = True
                self._ed_rebuild_analysis()
        elif sym == 127:  # Delete
            self._ed_push_undo()
            ln = self.tv_lines[self.ed_cur_line]
            if self.ed_cur_col < len(ln):
                self.tv_lines[self.ed_cur_line] = ln[:self.ed_cur_col] + ln[self.ed_cur_col + 1:]
                self.ed_dirty = True
                self._ed_rebuild_analysis()
            elif self.ed_cur_line + 1 < len(self.tv_lines):
                self.tv_lines[self.ed_cur_line] += self.tv_lines[self.ed_cur_line + 1]
                del self.tv_lines[self.ed_cur_line + 1]
                self.ed_dirty = True
                self._ed_rebuild_analysis()
        elif sym == 9:  # Tab
            step = "  " if self.ed_lang == "json" else "    "
            self._ed_handle_text_input(step)


    def draw_text_viewer(self):
        # -------- VS CODE DARK+ CODE & TEXT EDITOR --------
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (20, 22, 26))

        # Editor Header + Clickable Toolbar (y=28..56)
        ty = 28
        self.fill_rect(0, ty, SCREEN_W, 28, (32, 34, 40))
        self.fill_rect(0, ty + 27, SCREEN_W, 1, C_DIVIDER)

        # Language Badge (PY / JSON / SH / CFG / TXT)
        blbl, bcol = ce.lang_badge(self.ed_lang)
        bw = max(26, self.measure_text(blbl, self.font_sbold)[0] + 10)
        self.fill_rrect(8, ty + 5, bw, 18, 4, (40, 46, 58))
        self.draw_rrect(8, ty + 5, bw, 18, 4, bcol)
        self.draw_text(blbl, 8 + bw // 2, ty + 14, self.font_sbold, bcol, align="center_both")

        # File name + modified asterisk
        fn_x = 14 + bw
        title_str = self.tv_title + (" *" if self.ed_dirty else "")
        self.draw_text(title_str, fn_x, ty + 7, self.font_bold, C_AMBER if self.ed_dirty else C_TEXT,
                       max_w=245 - fn_x)

        # Right-side Compact Clickable Toolbar
        btns = [
            ("save", "Save", C_GREEN if self.ed_dirty else C_TEXT_SUB, self.ed_dirty),
            ("edit", "Edit", C_ACCENT, False),
            ("ins", "+Ln", C_TEXT_SUB, False),
            ("fold", "Fold", C_TEXT_SUB, False),
            ("fold_all", "Unfold" if self.ed_folded else "FoldAll", C_ACCENT if self.ed_folded else C_TEXT_SUB, False),
            ("fmt", "Fmt", C_AMBER, False) if self.ed_lang == "json" else ("undo", "Undo", C_TEXT_SUB if self.ed_undo else C_TEXT_DIM, False),
            ("menu", "Menu", C_ACCENT, False),
            ("close", "×", C_RED, False),
        ]
        # Measure from right to left so everything fits cleanly with zero overlap
        btn_specs = []
        bx_r = SCREEN_W - 8
        for bid, lbl, col, hi in reversed(btns):
            tw, _ = self.measure_text(lbl, self.font_sbold)
            pw = tw + (10 if bid != "close" else 14)
            bx_r -= pw
            btn_specs.append((bx_r, pw, bid, lbl, col, hi))
            bx_r -= 4

        allow_hov = (self.modal == "text_view")
        for bx, pw, bid, lbl, col, hi in btn_specs:
            hov = allow_hov and self._hover_in(bx, ty + 4, pw, 20, allow_under_modal=True)
            if hi:
                self.fill_rrect(bx, ty + 4, pw, 20, 4, (36, 94, 58) if hov else (28, 72, 46))
                self.draw_rrect(bx, ty + 4, pw, 20, 4, C_GREEN)
            elif hov:
                self.fill_rrect(bx, ty + 4, pw, 20, 4, (58, 64, 76))
            else:
                self.fill_rrect(bx, ty + 4, pw, 20, 4, (40, 42, 48))
            self.draw_text(lbl, bx + pw // 2, ty + 14, self.font_sbold, col, align="center_both")
            self._add_hit(bx, ty + 4, pw, 20, "tv_close" if bid == "close" else "ed_btn", bid)

        # -------- CODE CANVAS (y=56..STATUS_Y) --------
        code_top = 58
        line_h = 16
        vis_h = self._ed_vis_height()
        gutter_x = 38
        fold_x = 54
        text_x = 56
        code_w = SCREEN_W - text_x - 8

        # Line number & fold gutter background
        self.fill_rect(0, 56, fold_x, self.STATUS_Y - 56, (25, 27, 32))
        self.fill_rect(fold_x, 56, 1, self.STATUS_Y - 56, (44, 48, 56))

        n_vis = len(self.ed_vis_rows)
        char_w = max(5, self.mono_cw)
        max_vis_chars = max(20, code_w // char_w + 2)

        for row in range(vis_h):
            vidx = self.tv_scroll + row
            if vidx >= n_vis:
                break
            li, hidden_cnt = self.ed_vis_rows[vidx]
            ry = code_top + row * line_h
            is_cur = (li == self.ed_cur_line)
            is_err = (li == self.ed_error_line)
            hov_ln = allow_hov and self._hover_in(fold_x + 1, ry, SCREEN_W - fold_x - 8, line_h, allow_under_modal=True)

            if is_err:
                self.fill_rect(fold_x + 1, ry, SCREEN_W - fold_x - 8, line_h, (72, 28, 32))
            elif is_cur:
                self.fill_rect(fold_x + 1, ry, SCREEN_W - fold_x - 8, line_h, (34, 42, 56))
                self.fill_rect(fold_x + 1, ry, 2, line_h, C_ACCENT)
            elif hov_ln:
                self.fill_rect(fold_x + 1, ry, SCREEN_W - fold_x - 8, line_h, (28, 31, 38))

            # Line number
            self.draw_text(f"{li + 1:4d}", gutter_x - 3, ry + 2, self.font_mono,
                           C_TEXT if is_cur else (C_RED if is_err else C_TEXT_DIM), align="right")

            # Fold Gutter Chevron (v unfolded, > folded)
            if li in self.ed_folds:
                is_folded = (hidden_cnt > 0)
                fhov = allow_hov and self._hover_in(gutter_x, ry, fold_x - gutter_x, line_h, allow_under_modal=True)
                if fhov:
                    self.fill_rrect(gutter_x + 1, ry + 1, fold_x - gutter_x - 2, line_h - 2, 3, (52, 62, 78))
                chev = ">" if is_folded else "v"
                ccol = C_ACCENT if (is_folded or fhov or is_cur) else C_TEXT_DIM
                self.draw_text(chev, gutter_x + (fold_x - gutter_x) // 2, ry + line_h // 2,
                               self.font_sbold, ccol, align="center_both")
                self._add_hit(gutter_x, ry, fold_x - gutter_x, line_h, "ed_fold", li)

            # Clickable code line hit-rect
            self._add_hit(text_x, ry, code_w, line_h, "ed_line", li)

            # Syntax-Colored Token Spans (with horizontal scroll clipping)
            self.set_clip((text_x, ry, code_w, line_h))
            spans = self.ed_tokens[li] if li < len(self.ed_tokens) else [(self.tv_lines[li], ce.SYN_DEFAULT)]
            col_pos = 0
            px = text_x
            h_start = self.tv_hscroll
            h_end = h_start + max_vis_chars
            for tok, tcol in spans:
                tlen = len(tok)
                tok_end = col_pos + tlen
                if tok_end > h_start and col_pos < h_end:
                    s0 = max(0, h_start - col_pos)
                    s1 = min(tlen, h_end - col_pos)
                    sub = tok[s0:s1]
                    if sub:
                        # Advance using monospace char_w for perfect caret & mouse column alignment
                        draw_x = text_x + (col_pos + s0 - h_start) * char_w
                        self.draw_text(sub, draw_x, ry + 2, self.font_mono, tcol)
                        px = max(px, draw_x + len(sub) * char_w)
                col_pos = tok_end

            # Blinking text caret on current line (visible both in normal editor & while inline OSK is open!)
            show_caret = (self.modal == "text_view") or (self.modal == "osk" and self.osk_inline)
            if is_cur and show_caret and int(time.time() * 2.2) % 2 == 0:
                cx = text_x + (self.ed_cur_col - h_start) * char_w
                if text_x <= cx < text_x + code_w:
                    self.fill_rect(cx, ry + 1, 2, line_h - 2, C_ACCENT)

            # Folded badge pill "... (N lines)"
            if hidden_cnt > 0:
                pill_txt = f"... ({hidden_cnt} lines)"
                pw, _ = self.measure_text(pill_txt, self.font_small)
                pill_x = min(text_x + code_w - pw - 10, max(text_x + 4, px + 6))
                self.fill_rrect(pill_x, ry + 1, pw + 10, line_h - 2, 3, (36, 52, 72))
                self.draw_rrect(pill_x, ry + 1, pw + 10, line_h - 2, 3, C_ACCENT)
                self.draw_text(pill_txt, pill_x + 5, ry + 2, self.font_small, C_ACCENT)
                self._add_hit(pill_x, ry, pw + 10, line_h, "ed_fold", li)

            self.set_clip(None)

        # Right scrollbar
        if n_vis > vis_h:
            self._draw_right_scrollbar(code_top, self.STATUS_Y - code_top - 4, self.tv_scroll, vis_h, n_vis)

        # -------- EDITOR STATUS BAR (y=434..456) --------
        sy = self.STATUS_Y
        self.fill_rect(0, sy, SCREEN_W, 22, C_STATUS_BG)
        self.fill_rect(0, sy, SCREEN_W, 1, C_DIVIDER)
        if self.ed_error_msg:
            self.draw_text(self.ed_error_msg, 10, sy + 5, self.font_sbold, C_RED, max_w=490)
        else:
            st_parts = [
                f"Ln {self.ed_cur_line + 1}, Col {self.ed_cur_col + 1}",
                f"{len(self.tv_lines)} lines",
                f"{len(self.ed_folds)} blocks",
            ]
            if self.ed_folded:
                st_parts.append(f"{len(self.ed_folded)} folded")
            self.draw_text("   |   ".join(st_parts), 10, sy + 5, self.font_small, C_TEXT_SUB, max_w=470)

        if self.mouse_slow:
            self.draw_text("SLOW CURSOR (B+Stick)", SCREEN_W - 10, sy + 5, self.font_sbold, C_AMBER, align="right")
        else:
            r_lbl = f"{self.ed_lang.upper()}  |  {'MODIFIED' if self.ed_dirty else 'SAVED'}"
            self.draw_text(r_lbl, SCREEN_W - 10, sy + 5, self.font_sbold,
                           C_AMBER if self.ed_dirty else C_GREEN, align="right")

        # -------- EDITOR GAMEPAD FOOTER (y=456..480) --------
        fy = self.FOOTER_Y
        self.fill_rect(0, fy, SCREEN_W, 24, C_FOOTER_BG)
        self.fill_rect(0, fy, SCREEN_W, 1, (44, 44, 44))
        hints = [
            ("A", "Edit"), ("Y", "Fold"), ("X", "Menu"),
            ("L1/R1", "All +/-"), ("SEL", "Fmt" if self.ed_lang == "json" else "+Ln"),
            ("START", "Save"), ("B", "Close"),
        ]
        x = 8
        for k, lbl in hints:
            kw, _ = self.measure_text(k, self.font_sbold)
            pw = kw + 8
            self.fill_rrect(x, fy + 4, pw, 16, 3, (44, 48, 56))
            self.draw_text(k, x + pw // 2, fy + 12, self.font_sbold, C_ACCENT, align="center_both")
            x += pw + 4
            lw = self.draw_text(lbl, x, fy + 6, self.font_small, C_TEXT_SUB)
            x += lw + 9



class ImageEditorControllerMixin:
    """Image Viewer & Full Image Editor (Crop, Resize, Brightness, Contrast, Pencil+AA)."""

    def _load_image_viewer_idx(self, idx: int):
        if self.iv_tex:
            sdl.SDL_DestroyTexture(self.iv_tex)
            self.iv_tex = None
        if self.img_doc:
            self.img_doc.close()
        if not self.iv_paths:
            return
        self.iv_idx = idx % len(self.iv_paths)
        p = self.iv_paths[self.iv_idx]
        tex = img.IMG_LoadTexture(self.rend, p.encode("utf-8", "ignore"))
        if tex:
            w, h = ctypes.c_int(0), ctypes.c_int(0)
            sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
            self.iv_tex, self.iv_w, self.iv_h = tex, w.value, h.value
            self.iv_zoom = 1.0
        else:
            self.show_toast("Cannot decode image", 1.6)

    def open_image_viewer(self, path: str):
        items = self._visible_entries()
        imgs = [e["path"] for e in items if e["kind"] == "image"]
        if path not in imgs:
            imgs = [path]
        self.iv_paths = imgs
        self._load_image_viewer_idx(imgs.index(path))
        self.modal = "img_view"

    # -----------------------------------------------------------------------
    # Native SDL2 Image Editor (Open, Resize, Crop, Brightness/Contrast, AA Pencil, Save/Save As)
    # -----------------------------------------------------------------------
    def open_image_editor(self, path: str):
        ok, msg = self.img_doc.load(path)
        if not ok:
            self.show_toast(msg, 2.2)
            return
        if self.iv_tex:
            sdl.SDL_DestroyTexture(self.iv_tex)
            self.iv_tex = None
        self.ie_tool = "pencil"
        self.ie_zoom = 1.0
        self.ie_pan_x = 0.0
        self.ie_pan_y = 0.0
        self.ie_drawing = False
        self.ie_last_pt = None
        self.ie_panning = False
        self.ie_cropping = False
        self.ie_bright = 0
        self.ie_contrast = 0
        self.ie_dragging_slider = None
        self.ie_res_w = self.img_doc.w
        self.ie_res_h = self.img_doc.h
        self.ie_res_lock = True
        self._ie_reset_crop()
        self.mouse_active = True
        self.mouse_visible = True
        self.mouse_last_move = time.time()
        self.modal = "img_edit"
        self.show_toast(f"Image Editor: {os.path.basename(path)} ({self.img_doc.w}x{self.img_doc.h})", 1.8)

    def _ie_reset_crop(self):
        w, h = self.img_doc.w, self.img_doc.h
        m_x = max(0, w // 10)
        m_y = max(0, h // 10)
        self.ie_crop = [m_x, m_y, max(m_x + 1, w - m_x), max(m_y + 1, h - m_y)]

    def _ie_set_tool(self, tool: str):
        if self.ie_tool == "bc" and tool != "bc":
            self.img_doc.cancel_bc_preview()
            self.ie_bright = 0
            self.ie_contrast = 0
        self.ie_tool = tool
        self.ie_drawing = False
        self.ie_cropping = False
        self.ie_panning = False
        self.ie_dragging_slider = None
        if tool == "crop":
            self._ie_reset_crop()
        elif tool == "resize":
            self.ie_res_w = self.img_doc.w
            self.ie_res_h = self.img_doc.h
        elif tool == "bc":
            self.ie_bright = 0
            self.ie_contrast = 0
            self.ie_bc_focus = 0
            self.img_doc.begin_bc_preview()

    def _ie_screen_to_img(self, sx: float, sy: float) -> tuple[float, float]:
        ix, iy, iw, ih = self.ie_img_rect
        fx = (sx - ix) * self.img_doc.w / max(1, iw)
        fy = (sy - iy) * self.img_doc.h / max(1, ih)
        return fx, fy

    def _ie_apply_crop(self):
        x0, y0, x1, y1 = self.ie_crop
        cx, cy = min(x0, x1), min(y0, y1)
        cw, ch = abs(x1 - x0), abs(y1 - y0)
        if cw < 2 or ch < 2:
            self.show_toast("Crop area too small", 1.5)
            return
        ok, msg = self.img_doc.crop(cx, cy, cw, ch)
        self.show_toast(msg, 1.8)
        if ok:
            self.ie_pan_x = 0.0
            self.ie_pan_y = 0.0
            self.ie_zoom = 1.0
            self.ie_tool = "pencil"

    def _ie_apply_resize(self):
        ok, msg = self.img_doc.resize(self.ie_res_w, self.ie_res_h)
        self.show_toast(msg, 1.8)
        if ok:
            self.ie_pan_x = 0.0
            self.ie_pan_y = 0.0
            self.ie_zoom = 1.0
            self.ie_tool = "pencil"

    def _ie_scale_preset(self, mult: float = 0.0, exact: tuple[int, int] = None):
        if exact:
            self.ie_res_w, self.ie_res_h = exact
        else:
            self.ie_res_w = max(1, min(4096, int(round(self.img_doc.w * mult))))
            self.ie_res_h = max(1, min(4096, int(round(self.img_doc.h * mult))))

    def _ie_edit_resize_dim(self, axis: str):
        cur_val = str(self.ie_res_w if axis == "w" else self.ie_res_h)
        def _apply(val: str):
            try:
                num = max(1, min(4096, int(val.strip())))
            except ValueError:
                self.show_toast("Enter a valid number (1-4096)", 1.6)
                return
            if axis == "w":
                self.ie_res_w = num
                if self.ie_res_lock and self.img_doc.w > 0:
                    self.ie_res_h = max(1, min(4096, int(round(num * self.img_doc.h / self.img_doc.w))))
            else:
                self.ie_res_h = num
                if self.ie_res_lock and self.img_doc.h > 0:
                    self.ie_res_w = max(1, min(4096, int(round(num * self.img_doc.w / self.img_doc.h))))
        self.open_osk(
            f"Resize {'Width' if axis == 'w' else 'Height'} (px)",
            cur_val, _apply, max_len=6, return_modal="img_edit",
        )

    def _ie_save(self, target_path: str = None) -> bool:
        if self.ie_tool == "bc":
            self.img_doc.commit_bc_preview(self.ie_bright, self.ie_contrast)
            self.ie_bright = 0
            self.ie_contrast = 0
            self.ie_tool = "pencil"
        ok, msg = self.img_doc.save(target_path)
        self.show_toast(msg, 2.0)
        if ok:
            self.thumbs.clear()
            self._load_directory(
                self.current_path, push_history=False, sync_tree=False,
                keep_sel_name=os.path.basename(self.img_doc.path),
            )
        return ok

    def _ie_save_as(self):
        cur_name = os.path.basename(self.img_doc.path) if self.img_doc.path else "image.png"
        stem, ext = os.path.splitext(cur_name)
        if ext.lower() not in (".png", ".jpg", ".jpeg", ".bmp"):
            ext = ".png"
        default_name = f"{stem}_edit{ext}"
        folder = os.path.dirname(self.img_doc.path) or (self.current_path if self.current_path != VIRTUAL_THIS_PC else "/mnt/mmc")

        def _do_save_as(new_name: str):
            new_name = new_name.strip().replace("/", "")
            if not new_name:
                return
            self._ie_save(os.path.join(folder, new_name))

        self.open_osk("Save Image As (.png/.jpg/.bmp)", default_name, _do_save_as, max_len=64, return_modal="img_edit")

    def _ie_open_picker(self):
        folder = os.path.dirname(self.img_doc.path) if self.img_doc.path else self.current_path
        items = []
        try:
            for fn in sorted(os.listdir(folder), key=lambda s: s.lower()):
                if os.path.splitext(fn)[1].lower() in IMG_EXTS:
                    items.append((f"ie_open::{os.path.join(folder, fn)}", fn))
        except OSError:
            pass
        items.append(("ie_open_path", "Type Image Path (OSK)..."))
        self.menu_items = items
        self.menu_idx = 0
        self.menu_return_modal = "img_edit"
        self.modal = "menu"

    def _ie_open_menu(self):
        items = [
            ("ie_open_pick", "Open Image..."),
            ("ie_save", f"Save{' *' if self.img_doc.dirty else ''}"),
            ("ie_save_as", "Save As..."),
            ("ie_tool_pencil", "Tool: Pencil"),
            ("ie_toggle_aa", f"Pencil Anti-Aliasing: {'ON' if self.ie_aa else 'OFF'}"),
            ("ie_size_up", f"Pencil Size + ({self.ie_size}px)"),
            ("ie_size_dn", f"Pencil Size - ({self.ie_size}px)"),
            ("ie_tool_crop", "Tool: Crop Image"),
            ("ie_tool_resize", "Tool: Resize Image"),
            ("ie_tool_bc", "Tool: Brightness & Contrast"),
            ("ie_tool_pick", "Tool: Eyedropper (Color Picker)"),
            ("ie_tool_pan", "Tool: Pan / Zoom"),
            ("ie_undo", f"Undo ({len(self.img_doc.undo_stack)})"),
            ("ie_help", "Help / Image Editor Guide"),
            ("ie_close", "Close Image Editor"),
        ]
        self.menu_items = items
        self.menu_idx = 0
        self.menu_return_modal = "img_edit"
        self.modal = "menu"

    def _ie_close_now(self):
        self.img_doc.cancel_bc_preview()
        self.img_doc.close()
        self.modal = None

    def _ie_request_close(self):
        if self.ie_tool == "bc":
            self.img_doc.cancel_bc_preview()
            self.ie_bright = 0
            self.ie_contrast = 0
            self.ie_tool = "pencil"
        if self.img_doc.dirty:
            self.open_confirm(
                "Unsaved Image",
                [f"Discard unsaved edits to \"{os.path.basename(self.img_doc.path)}\"?", "Press Confirm to discard or Cancel to keep editing."],
                self._ie_close_now,
                return_modal="img_edit",
            )
        else:
            self._ie_close_now()


    def draw_image_viewer(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (12, 12, 14))
        name = os.path.basename(self.iv_paths[self.iv_idx]) if self.iv_paths else ""
        self.fill_rect(0, 28, SCREEN_W, 24, (28, 28, 32))
        self.draw_text(f"{name}  ({self.iv_w}x{self.iv_h})  [{self.iv_idx + 1}/{len(self.iv_paths)}]",
                       12, 33, self.font_bold, C_TEXT, max_w=430)

        # Prominent Edit Image button in top bar
        ex, ew = SCREEN_W - 146, 78
        ehov = self._hover_in(ex, 30, ew, 20, allow_under_modal=True)
        self.fill_rrect(ex, 30, ew, 20, 4, (44, 86, 124) if ehov else (32, 62, 92))
        self.draw_rrect(ex, 30, ew, 20, 4, C_ACCENT)
        self.draw_text("[A] Edit", ex + ew // 2, 40, self.font_sbold, C_ACCENT, align="center_both")
        self._add_hit(ex, 30, ew, 20, "iv_edit")

        self.draw_text(f"{int(self.iv_zoom * 100)}%", SCREEN_W - 12, 33, self.font_sbold, C_ACCENT, align="right")
        self._add_hit(SCREEN_W - 64, 28, 64, 24, "iv_close")

        if self.iv_tex and self.iv_w > 0 and self.iv_h > 0:
            aw, ah = SCREEN_W - 20, SCREEN_H - 80
            sc = min(aw / self.iv_w, ah / self.iv_h) * self.iv_zoom
            dw, dh = int(self.iv_w * sc), int(self.iv_h * sc)
            dst = SDL_Rect((SCREEN_W - dw) // 2, 54 + (ah - dh) // 2, dw, dh)
            self.set_clip((0, 52, SCREEN_W, ah + 4))
            sdl.SDL_RenderCopy(self.rend, self.iv_tex, None, ctypes.byref(dst))
            self.set_clip(None)

        self.fill_rect(0, SCREEN_H - 22, SCREEN_W, 22, C_FOOTER_BG)
        self.draw_text("[A] Edit Image   [L1/R1 or L/R] Prev/Next   [Up/Down] Zoom   [B] Close",
                       SCREEN_W // 2, SCREEN_H - 11, self.font_small, C_TEXT_SUB, align="center_both")

    def draw_image_editor(self):
        """Native SDL2 Image Editor: Open, Resize, Crop, Brightness/Contrast, AA Pencil, Size, Save/Save As."""
        doc = self.img_doc
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (20, 22, 26))
        allow_hov = (self.modal == "img_edit")

        # -------- TOP TOOLBAR (y=28..56) --------
        ty = 28
        self.fill_rect(0, ty, SCREEN_W, 28, (32, 34, 40))
        self.fill_rect(0, ty + 27, SCREEN_W, 1, C_DIVIDER)
        self.fill_rrect(8, ty + 5, 34, 18, 4, (44, 40, 62))
        self.draw_rrect(8, ty + 5, 34, 18, 4, C_PURPLE)
        self.draw_text("IMG", 25, ty + 14, self.font_sbold, C_PURPLE, align="center_both")

        fname = os.path.basename(doc.path) if doc.path else "Untitled.png"
        t_lbl = f"{fname}{'*' if doc.dirty else ''} ({doc.w}x{doc.h})"
        self.draw_text(t_lbl, 48, ty + 7, self.font_bold, C_AMBER if doc.dirty else C_TEXT, max_w=246)

        top_btns = [
            ("open", "Open", C_TEXT_SUB, False),
            ("save", "Save", C_GREEN if doc.dirty else C_TEXT_SUB, doc.dirty),
            ("save_as", "SaveAs", C_ACCENT, False),
            ("undo", "Undo", C_TEXT_SUB if doc.undo_stack else C_TEXT_DIM, False),
            ("zoom", f"{int(self.ie_zoom * 100)}%", C_TEXT_SUB, False),
            ("menu", "Menu", C_ACCENT, False),
            ("close", "×", C_RED, False),
        ]
        bx_r = SCREEN_W - 8
        specs = []
        for bid, lbl, col, hi in reversed(top_btns):
            tw, _ = self.measure_text(lbl, self.font_sbold)
            pw = tw + (10 if bid != "close" else 14)
            bx_r -= pw
            specs.append((bx_r, pw, bid, lbl, col, hi))
            bx_r -= 4
        for bx, pw, bid, lbl, col, hi in specs:
            hov = allow_hov and self._hover_in(bx, ty + 4, pw, 20, allow_under_modal=True)
            if hi:
                self.fill_rrect(bx, ty + 4, pw, 20, 4, (36, 94, 58) if hov else (28, 72, 46))
                self.draw_rrect(bx, ty + 4, pw, 20, 4, C_GREEN)
            else:
                self.fill_rrect(bx, ty + 4, pw, 20, 4, (58, 64, 76) if hov else (40, 42, 48))
            self.draw_text(lbl, bx + pw // 2, ty + 14, self.font_sbold, col, align="center_both")
            self._add_hit(bx, ty + 4, pw, 20, "ie_close" if bid == "close" else "ie_top", bid)

        # -------- LEFT TOOL RAIL (x=0..86, y=56..STATUS_Y) --------
        rail_w = 86
        self.fill_rect(0, 56, rail_w, self.STATUS_Y - 56, (26, 28, 33))
        self.fill_rect(rail_w, 56, 1, self.STATUS_Y - 56, C_DIVIDER)

        tools = [
            ("pencil", "Pencil"),
            ("crop", "Crop"),
            ("resize", "Resize"),
            ("bc", "Bright/Ctr"),
            ("pick", "Eyedrop"),
            ("pan", "Pan/Zoom"),
        ]
        ry = 62
        for tid, tlbl in tools:
            act = (self.ie_tool == tid)
            hov = allow_hov and self._hover_in(6, ry, rail_w - 12, 23, allow_under_modal=True)
            self.fill_rrect(6, ry, rail_w - 12, 23, 4, C_SEL_BG if act else (C_HOVER if hov else (36, 38, 44)))
            if act:
                self.draw_rrect(6, ry, rail_w - 12, 23, 4, C_ACCENT)
                self.fill_rect(7, ry + 4, 3, 15, C_ACCENT)
            self.draw_text(tlbl, 14, ry + 5, self.font_sbold if act else self.font_small,
                           C_TEXT if act else C_TEXT_SUB)
            self._add_hit(6, ry, rail_w - 12, 23, "ie_tool", tid)
            ry += 26

        # Divider + Pencil Controls (Anti-Aliasing + Size + Color Swatches)
        self.fill_rect(8, ry + 2, rail_w - 16, 1, C_DIVIDER)
        ry += 8

        # Anti-Aliasing Toggle
        aa_hov = allow_hov and self._hover_in(6, ry, rail_w - 12, 21, allow_under_modal=True)
        self.fill_rrect(6, ry, rail_w - 12, 21, 4,
                        (32, 70, 52) if self.ie_aa else (50, 44, 44))
        if self.ie_aa or aa_hov:
            self.draw_rrect(6, ry, rail_w - 12, 21, 4, C_GREEN if self.ie_aa else C_BORDER)
        self.draw_text(f"AA: {'ON' if self.ie_aa else 'OFF'}", rail_w // 2, ry + 10, self.font_sbold,
                       C_GREEN if self.ie_aa else C_TEXT_SUB, align="center_both")
        self._add_hit(6, ry, rail_w - 12, 21, "ie_aa")
        ry += 25

        # Pencil Size Control (- [Size] +)
        self.fill_rrect(6, ry, 20, 21, 4, (46, 50, 58))
        self.draw_text("-", 16, ry + 10, self.font_bold, C_TEXT, align="center_both")
        self._add_hit(6, ry, 20, 21, "ie_size", -1)

        self.draw_text(f"{self.ie_size}px", rail_w // 2, ry + 10, self.font_sbold, C_ACCENT, align="center_both")

        self.fill_rrect(rail_w - 26, ry, 20, 21, 4, (46, 50, 58))
        self.draw_text("+", rail_w - 16, ry + 10, self.font_bold, C_TEXT, align="center_both")
        self._add_hit(rail_w - 26, ry, 20, 21, "ie_size", +1)
        ry += 27

        # Active Color Preview Swatch
        self.fill_rrect(6, ry, rail_w - 12, 14, 3, self.ie_color)
        self.draw_rrect(6, ry, rail_w - 12, 14, 3, C_TEXT)
        ry += 19

        # 4x4 Palette Swatches
        sw = 16
        gap = 3
        for idx, col in enumerate(ie.PALETTE_COLORS):
            r_i, c_i = idx // 4, idx % 4
            sx = 6 + c_i * (sw + gap)
            sy = ry + r_i * (sw + gap)
            self.fill_rect(sx, sy, sw, sw, col)
            if col == self.ie_color:
                self.draw_rect(sx - 1, sy - 1, sw + 2, sw + 2, C_ACCENT)
            else:
                self.draw_rect(sx, sy, sw, sw, (60, 64, 72))
            self._add_hit(sx, sy, sw, sw, "ie_color", col)

        # -------- MAIN CANVAS (x=87..640, y=56..STATUS_Y) --------
        cx0, cy0 = rail_w + 1, 56
        cw, ch = SCREEN_W - cx0, self.STATUS_Y - cy0
        self.fill_rect(cx0, cy0, cw, ch, (18, 19, 23))
        self._add_hit(cx0, cy0, cw, ch, "ie_canvas")

        if doc.tex and doc.w > 0 and doc.h > 0:
            aw, ah = cw - 24, ch - 24
            base_sc = min(aw / doc.w, ah / doc.h)
            sc = base_sc * self.ie_zoom
            dw, dh = max(1, int(round(doc.w * sc))), max(1, int(round(doc.h * sc)))
            ix = int(cx0 + (cw - dw) // 2 + self.ie_pan_x)
            iy = int(cy0 + (ch - dh) // 2 + self.ie_pan_y)
            self.ie_img_rect = (ix, iy, dw, dh)

            self.set_clip((cx0, cy0, cw, ch))
            # Subtle checkerboard behind image (shows PNG transparency cleanly)
            ck = 10
            for gy in range(max(cy0, iy), min(cy0 + ch, iy + dh), ck):
                for gx in range(max(cx0, ix), min(cx0 + cw, ix + dw), ck):
                    odd = ((gx - ix) // ck + (gy - iy) // ck) % 2
                    self.fill_rect(gx, gy, min(ck, ix + dw - gx), min(ck, iy + dh - gy),
                                   (34, 36, 42) if odd else (44, 46, 54))

            dst = SDL_Rect(ix, iy, dw, dh)
            sdl.SDL_RenderCopy(self.rend, doc.tex, None, ctypes.byref(dst))
            self.draw_rect(ix - 1, iy - 1, dw + 2, dh + 2, (74, 78, 88))

            # ---- CROP OVERLAY ----
            if self.ie_tool == "crop":
                x0, y0, x1, y1 = self.ie_crop
                lx, rx_c = min(x0, x1), max(x0, x1)
                ty_c, by_c = min(y0, y1), max(y0, y1)
                sx0 = ix + int(round(lx * dw / max(1, doc.w)))
                sy0 = iy + int(round(ty_c * dh / max(1, doc.h)))
                sx1 = ix + int(round(rx_c * dw / max(1, doc.w)))
                sy1 = iy + int(round(by_c * dh / max(1, doc.h)))
                # Dim outside crop region
                self.fill_rect(ix, iy, dw, max(0, sy0 - iy), (0, 0, 0), 140)
                self.fill_rect(ix, sy1, dw, max(0, (iy + dh) - sy1), (0, 0, 0), 140)
                self.fill_rect(ix, sy0, max(0, sx0 - ix), max(0, sy1 - sy0), (0, 0, 0), 140)
                self.fill_rect(sx1, sy0, max(0, (ix + dw) - sx1), max(0, sy1 - sy0), (0, 0, 0), 140)
                # Rule-of-thirds & cyan crop border
                bw_c, bh_c = max(1, sx1 - sx0), max(1, sy1 - sy0)
                self.draw_rect(sx0, sy0, bw_c, bh_c, C_ACCENT)
                self.draw_line(sx0 + bw_c // 3, sy0, sx0 + bw_c // 3, sy1, (96, 205, 255), 90)
                self.draw_line(sx0 + 2 * bw_c // 3, sy0, sx0 + 2 * bw_c // 3, sy1, (96, 205, 255), 90)
                self.draw_line(sx0, sy0 + bh_c // 3, sx1, sy0 + bh_c // 3, (96, 205, 255), 90)
                self.draw_line(sx0, sy0 + 2 * bh_c // 3, sx1, sy0 + 2 * bh_c // 3, (96, 205, 255), 90)
                for hx, hy in ((sx0, sy0), (sx1, sy0), (sx0, sy1), (sx1, sy1)):
                    self.fill_rect(hx - 3, hy - 3, 7, 7, C_ACCENT)

            # Live circular brush preview ring on canvas in Pencil mode
            if self.ie_tool == "pencil" and self.mouse_visible and cx0 <= self.mouse_x < SCREEN_W and cy0 <= self.mouse_y < self.STATUS_Y:
                rad_px = max(2, int(round(self.ie_size * 0.5 * dw / max(1, doc.w))))
                gfx.circleRGBA(self.rend, int(self.mouse_x), int(self.mouse_y), rad_px,
                               self.ie_color[0], self.ie_color[1], self.ie_color[2], 210)
                gfx.circleRGBA(self.rend, int(self.mouse_x), int(self.mouse_y), rad_px + 1, 255, 255, 255, 120)

            self.set_clip(None)

        # ---- CROP ACTION BAR ----
        if self.ie_tool == "crop":
            x0, y0, x1, y1 = self.ie_crop
            crop_w, crop_h = abs(x1 - x0), abs(y1 - y0)
            bar_x, bar_y, bar_w, bar_h = cx0 + (cw - 330) // 2, self.STATUS_Y - 40, 330, 32
            self.fill_rrect(bar_x, bar_y, bar_w, bar_h, 6, (30, 34, 42), 240)
            self.draw_rrect(bar_x, bar_y, bar_w, bar_h, 6, C_ACCENT)
            self.draw_text(f"Crop: {crop_w}x{crop_h}", bar_x + 12, bar_y + 9, self.font_sbold, C_TEXT)
            for bx, bw_b, act, lbl, bg in (
                (bar_x + 126, 76, "apply", "Apply Crop", (28, 96, 56)),
                (bar_x + 208, 54, "reset", "Reset", (50, 54, 62)),
                (bar_x + 268, 54, "cancel", "Cancel", (72, 42, 46)),
            ):
                self.fill_rrect(bx, bar_y + 5, bw_b, 22, 4, bg)
                self.draw_text(lbl, bx + bw_b // 2, bar_y + 16, self.font_sbold, C_TEXT, align="center_both")
                self._add_hit(bx, bar_y + 5, bw_b, 22, "ie_crop_act", act)

        # ---- BRIGHTNESS & CONTRAST LIVE SLIDER BAR ----
        elif self.ie_tool == "bc":
            px, py, pw, ph = cx0 + (cw - 454) // 2, self.STATUS_Y - 104, 454, 96
            self.fill_rrect(px, py, pw, ph, 8, (30, 32, 38), 242)
            self.draw_rrect(px, py, pw, ph, 8, C_ACCENT)
            for idx_s, (key, lbl, val) in enumerate((
                ("bright", "Brightness", self.ie_bright),
                ("contrast", "Contrast", self.ie_contrast),
            )):
                sy = py + 12 + idx_s * 28
                is_f = (self.ie_bc_focus == idx_s)
                self.draw_text(lbl, px + 14, sy + 2, self.font_sbold, C_ACCENT if is_f else C_TEXT_SUB)
                tx0, tw_s = 222, 228
                self.fill_rrect(tx0, sy + 6, tw_s, 6, 3, (52, 56, 66))
                # Fill from center (0) to current value
                cx_zero = tx0 + tw_s // 2
                kx = tx0 + int((val + 100) / 200.0 * tw_s)
                self.fill_rect(min(cx_zero, kx), sy + 6, abs(kx - cx_zero), 6, C_ACCENT)
                gfx.filledCircleRGBA(self.rend, kx, sy + 9, 6, 96, 205, 255, 255)
                self._add_hit(tx0 - 8, sy - 2, tw_s + 16, 22, "ie_bc_slider", key)
                self.draw_text(f"{val:+d}", tx0 + tw_s + 14, sy + 2, self.font_sbold, C_TEXT)

            by = py + ph - 28
            for bx, bw_b, act, lbl, bg in (
                (px + 114, 72, "reset", "Reset", (52, 56, 64)),
                (px + 194, 88, "apply", "Apply", (28, 96, 56)),
                (px + 290, 76, "cancel", "Cancel", (76, 42, 46)),
            ):
                self.fill_rrect(bx, by, bw_b, 22, 4, bg)
                self.draw_text(lbl, bx + bw_b // 2, by + 11, self.font_sbold, C_TEXT, align="center_both")
                self._add_hit(bx, by, bw_b, 22, "ie_bc_act", act)

        # ---- RESIZE MODAL PANEL ----
        elif self.ie_tool == "resize":
            mw, mh = 364, 196
            mx, my = cx0 + (cw - mw) // 2, cy0 + (ch - mh) // 2
            self.fill_rrect(mx, my, mw, mh, 8, (32, 34, 40), 246)
            self.draw_rrect(mx, my, mw, mh, 8, C_ACCENT)
            self.draw_text(f"Resize Image  (Current: {doc.w} x {doc.h})", mx + 14, my + 12, self.font_h1, C_TEXT)
            self.fill_rect(mx + 12, my + 34, mw - 24, 1, C_DIVIDER)

            # Width / Height clickable fields + Aspect Lock toggle
            self.draw_text("Width:", mx + 16, my + 48, self.font_sbold, C_TEXT_SUB)
            self.fill_rrect(mx + 66, my + 43, 82, 24, 4, (22, 24, 30))
            self.draw_rrect(mx + 66, my + 43, 82, 24, 4, C_ACCENT)
            self.draw_text(str(self.ie_res_w), mx + 107, my + 55, self.font_bold, C_TEXT, align="center_both")
            self._add_hit(mx + 66, my + 43, 82, 24, "ie_res_act", "w")

            self.draw_text("Height:", mx + 160, my + 48, self.font_sbold, C_TEXT_SUB)
            self.fill_rrect(mx + 214, my + 43, 82, 24, 4, (22, 24, 30))
            self.draw_rrect(mx + 214, my + 43, 82, 24, 4, C_ACCENT)
            self.draw_text(str(self.ie_res_h), mx + 255, my + 55, self.font_bold, C_TEXT, align="center_both")
            self._add_hit(mx + 214, my + 43, 82, 24, "ie_res_act", "h")

            self.fill_rrect(mx + 304, my + 43, 46, 24, 4, (32, 70, 52) if self.ie_res_lock else (54, 56, 64))
            self.draw_text("Lock" if self.ie_res_lock else "Free", mx + 327, my + 55, self.font_sbold,
                           C_GREEN if self.ie_res_lock else C_TEXT_SUB, align="center_both")
            self._add_hit(mx + 304, my + 43, 46, 24, "ie_res_act", "lock")

            # Quick Presets
            self.draw_text("Presets:", mx + 16, my + 82, self.font_small, C_TEXT_DIM)
            presets = [
                ("p50", "50%"), ("p75", "75%"), ("p150", "150%"),
                ("p200", "200%"), ("p640", "640x480"), ("p320", "320x240"),
            ]
            px_b = mx + 16
            for pid, plbl in presets:
                pw_b = 44 if len(plbl) <= 4 else 64
                self.fill_rrect(px_b, my + 98, pw_b, 24, 4, (46, 50, 60))
                self.draw_text(plbl, px_b + pw_b // 2, my + 110, self.font_sbold, C_TEXT, align="center_both")
                self._add_hit(px_b, my + 98, pw_b, 24, "ie_res_act", pid)
                px_b += pw_b + 5

            # Apply / Cancel
            self.fill_rrect(mx + 68, my + mh - 40, 108, 28, 5, (28, 96, 56))
            self.draw_text("Apply Resize", mx + 122, my + mh - 26, self.font_bold, C_TEXT, align="center_both")
            self._add_hit(mx + 68, my + mh - 40, 108, 28, "ie_res_act", "apply")

            self.fill_rrect(mx + 188, my + mh - 40, 108, 28, 5, (76, 42, 46))
            self.draw_text("Cancel", mx + 242, my + mh - 26, self.font_bold, C_TEXT, align="center_both")
            self._add_hit(mx + 188, my + mh - 40, 108, 28, "ie_res_act", "cancel")

        # -------- IMAGE EDITOR STATUS BAR & FOOTER --------
        sy = self.STATUS_Y
        self.fill_rect(0, sy, SCREEN_W, 22, C_STATUS_BG)
        self.fill_rect(0, sy, SCREEN_W, 1, C_DIVIDER)
        st = f"{doc.w}x{doc.h}   |   Tool: {self.ie_tool.upper()}   |   Pencil: {self.ie_size}px (AA {'ON' if self.ie_aa else 'OFF'})   |   Zoom: {int(self.ie_zoom * 100)}%"
        self.draw_text(st, 10, sy + 5, self.font_small, C_TEXT_SUB, max_w=475)
        if self.mouse_slow:
            self.draw_text("SLOW CURSOR (B+Stick)", SCREEN_W - 10, sy + 5, self.font_sbold, C_AMBER, align="right")
        else:
            self.draw_text("MODIFIED" if doc.dirty else "SAVED", SCREEN_W - 10, sy + 5,
                           self.font_sbold, C_AMBER if doc.dirty else C_GREEN, align="right")

        fy = self.FOOTER_Y
        self.fill_rect(0, fy, SCREEN_W, 24, C_FOOTER_BG)
        self.fill_rect(0, fy, SCREEN_W, 1, (44, 44, 44))
        hints = [
            ("A+Stick", "Draw/Drag"), ("B+Stick", "Slow"), ("Y", "AA"),
            ("L1/R1", "Size"), ("X", "Tools"), ("START", "Save"), ("B", "Close"),
        ]
        x = 8
        for k, lbl in hints:
            kw, _ = self.measure_text(k, self.font_sbold)
            pw = kw + 8
            self.fill_rrect(x, fy + 4, pw, 16, 3, (44, 48, 56))
            self.draw_text(k, x + pw // 2, fy + 12, self.font_sbold, C_ACCENT, align="center_both")
            x += pw + 4
            lw = self.draw_text(lbl, x, fy + 6, self.font_small, C_TEXT_SUB)
            x += lw + 9

