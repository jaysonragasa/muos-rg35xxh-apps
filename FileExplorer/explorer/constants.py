#!/usr/bin/env python3
"""Constants, Fluent Dark palette, OSK layouts, Help tabs, and cursor bitmaps."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(APP_DIR, "explorer_state.json")
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

SCREEN_W = 640
SCREEN_H = 480

os.environ.setdefault("XDG_RUNTIME_DIR", "/var/run")
os.environ.setdefault("PIPEWIRE_RUNTIME_DIR", "/var/run")

# RG35XX H muOS-Keys button indices
BTN_VOL_DOWN = 1
BTN_VOL_UP   = 2
BTN_A        = 3
BTN_B        = 4
BTN_Y        = 5
BTN_X        = 6
BTN_L1       = 7
BTN_R1       = 8
BTN_SELECT   = 9
BTN_START    = 10
BTN_F        = 11
BTN_L3       = 12
BTN_L2       = 13
BTN_R2       = 14
BTN_R3       = 15

# Windows 11 Fluent Dark Mode Color Palette
C_CHROME      = (24, 24, 24)
C_TAB_ACTIVE  = (36, 36, 36)
C_RIBBON      = (32, 32, 32)
C_ADDR_BAR    = (31, 31, 31)
C_ADDR_BOX    = (44, 44, 44)
C_TREE_BG     = (25, 25, 25)
C_FILES_BG    = (28, 28, 28)
C_COL_HDR     = (33, 33, 33)
C_STATUS_BG   = (30, 30, 30)
C_FOOTER_BG   = (20, 20, 20)
C_DIVIDER     = (54, 54, 54)
C_BORDER      = (64, 64, 64)
C_HOVER       = (46, 46, 46)
C_SEL_BG      = (38, 66, 94)
C_SEL_INACT   = (42, 46, 52)
C_SEL_BORDER  = (96, 205, 255)   # Windows 11 Fluent Accent Blue
C_ACCENT      = (96, 205, 255)
C_ACCENT_DARK = (0, 120, 212)    # Classic Windows Blue
C_FOLDER      = (252, 205, 74)   # Windows 11 Golden Yellow Folder
C_FOLDER_TOP  = (224, 168, 34)
C_GREEN       = (108, 203, 95)
C_AMBER       = (252, 185, 65)
C_RED         = (255, 102, 102)
C_PURPLE      = (196, 152, 255)
C_TEXT        = (245, 245, 245)
C_TEXT_SUB    = (180, 184, 192)
C_TEXT_DIM    = (124, 128, 136)

# Special virtual paths
VIRTUAL_THIS_PC = "::this_pc"

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
AUD_EXTS = {".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac", ".opus"}
ARC_EXTS = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz"}
TXT_EXTS = {
    ".txt", ".log", ".md", ".py", ".sh", ".json", ".ini", ".cfg", ".conf",
    ".xml", ".html", ".htm", ".css", ".js", ".yaml", ".yml", ".csv", ".c",
    ".h", ".cpp", ".lua", ".gptk", ".inf", ".service", ".rules", ".m3u",
}
ROM_EXTS = {
    ".gba", ".gbc", ".gb", ".nes", ".sfc", ".smc", ".nds", ".n64", ".z64",
    ".iso", ".chd", ".cue", ".bin", ".pbp", ".cso", ".md", ".gen", ".sms",
    ".pce", ".psx", ".rom",
}

SORT_MODES = [
    ("name", "Name"),
    ("size", "Size"),
    ("date", "Date"),
    ("type", "Type"),
]
VIEW_MODES = [
    ("details", "Details"),
    ("grid", "Icons"),
    ("compact", "Compact"),
]

OSK_ROWS = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl."),
    list("zxcvbnm_-/"),
    ["CAPS", "SYM", "SPACE", "BKSP", "OK"],
]

OSK_SYM_ROWS = [
    list("1234567890"),
    list("{}[]()\"':;"),
    list(",.=+-_/\\|~"),
    list("!@#$%^&*<>"),
    ["ABC", "CLEAR", "SPACE", "BKSP", "OK"],
]

OSK_ED_ROWS = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl."),
    list("zxcvbnm_-/"),
    ["CAPS", "SYM", "SPACE", "BKSP", "ENTER"],
]

OSK_ED_SYM_ROWS = [
    list("1234567890"),
    list("{}[]()\"':;"),
    list(",.=+-_/\\|~"),
    list("!@#$%^&*<>"),
    ["ABC", "TAB", "SPACE", "BKSP", "ENTER"],
]

HELP_TABS = [
    ("Navigation", [
        ("D-Pad", "Browse Left Folder Tree or Right File Panel"),
        ("L1 / R1", "Switch focus between Left Tree and Right Files"),
        ("Tree Right / A", "Expand folder in Tree (or jump to Files)"),
        ("Tree Left", "Collapse folder (or jump to parent folder)"),
        ("A (Files)", "Open folder, Code Editor, Image Viewer, or Audio"),
        ("B", "Go Up one folder (or clear filter / selection / Quit)"),
        ("L2 / R2", "Navigate Back / Forward in folder history"),
        ("SELECT", "Cycle view: Details / Icons Grid / Compact"),
        ("X / START", "Open Actions Menu (Copy, Move, Zip, Pin, Help)"),
        ("Breadcrumbs", "Click any path segment, < > ^, or Filter box"),
        ("F + START", "Instant quit from anywhere"),
    ]),
    ("Mouse & Drag", [
        ("Left Stick", "Move Windows pointer cursor smoothly (or USB Mouse)"),
        ("B + Left Stick", "Slow Precision Mode (~4.6x slower, no accidental Back)"),
        ("Right Stick", "Scroll hovered pane, menu, or editor (or Mouse Wheel)"),
        ("A / L3 / Click", "Select item; double-tap A to open folder/file"),
        ("Checkbox / Y", "Toggle multi-file & multi-folder selection"),
        ("A + Left Stick", "Drag selected file(s)/folder(s) onto a folder -> COPY"),
        ("A + X + Stick", "Drag & Drop with Menu -> Copy Here / Move Here"),
        ("Tree Auto-Open", "Hold dragged items on a collapsed Tree folder to expand"),
        ("Drag Divider", "Hold A on Tree/Files border to resize Folder Tree"),
        ("X / Right-Click", "Open Context Menu for item under cursor"),
    ]),
    ("Code Editor", [
        ("Syntax Colors", "VS Code Dark+ for Python, JSON, Shell, INI, C/JS"),
        ("Y / Click v >", "Fold or Unfold block (click ... (N lines) to expand)"),
        ("L1 / R1", "Fold All / Unfold All code blocks"),
        ("A / Dbl-Click", "Edit current line with OSK (L1/R1 switches SYM/ABC)"),
        ("SELECT", "Format & Validate JSON (or Insert Auto-Indented Line)"),
        ("X / Right-Click", "Editor Menu (Insert, Duplicate, Delete, Indent, Undo)"),
        ("START / Save", "Save changes to disk (validates JSON automatically)"),
        ("USB Keyboard", "Direct typing, Enter auto-indent, Tab, Backspace"),
        ("Ctrl+S / Z / F", "Keyboard Save, Undo (40 steps), and Toggle Fold"),
        ("B / Close", "Close Editor (asks before discarding unsaved edits)"),
    ]),
    ("Image Editor", [
        ("How to Open", "X -> Edit Image, or press [A] Edit in Image Viewer"),
        ("A + Stick", "Draw Pencil stroke, drag Crop box, or drag Sliders"),
        ("B + A + Stick", "Slow pixel-precision drawing & cropping"),
        ("Y / AA Toggle", "Toggle Pencil Anti-Aliasing (Smooth ON / Pixel OFF)"),
        ("L1 / R1 / - +", "Adjust Pencil Size (1px to 32px) with live brush ring"),
        ("Crop Tool", "Drag crop area with rule-of-thirds, then Apply Crop"),
        ("Resize Tool", "Custom Width/Height (OSK), Aspect Lock, or Presets"),
        ("Bright / Ctr", "Real-time Brightness & Contrast sliders (-100..+100)"),
        ("Eyedrop / Pan", "Pick any color from image; L2/R2 or Wheel to Zoom"),
        ("START / SaveAs", "Save PNG/JPG/BMP, Save As new file, or Undo (15x)"),
    ]),
]


# Crisp Windows-style Arrow & Horizontal Resize Cursor Bitmaps
CURSOR_ARROW_MAP = [
    "B.............",
    "BB............",
    "BWB...........",
    "BWWB..........",
    "BWWWB.........",
    "BWWWWB........",
    "BWWWWWB.......",
    "BWWWWWWB......",
    "BWWWWWWWB.....",
    "BWWWWWWWWB....",
    "BWWWWWWWWWB...",
    "BWWWWWWBBBBB..",
    "BWWWBWWB......",
    "BWWB.BWWB.....",
    "BWB..BWWB.....",
    "BB....BWWB....",
    "B.....BWWB....",
    ".......BB.....",
]

CURSOR_HRESIZE_MAP = [
    "....B.....B....",
    "...BB.....BB...",
    "..BWB.....BWB..",
    ".BWWBBBBBBBWWB.",
    "BWWWWWWWWWWWWWB",
    ".BWWBBBBBBBWWB.",
    "..BWB.....BWB..",
    "...BB.....BB...",
    "....B.....B....",
]

CURSOR_VRESIZE_MAP = [
    "....B....",
    "...BWB...",
    "..BWWWB..",
    ".BWWWWWB.",
    "BBBBWBBBB",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "BBBBWBBBB",
    ".BWWWWWB.",
    "..BWWWB..",
    "...BWB...",
    "....B....",
]


