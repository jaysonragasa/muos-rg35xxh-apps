#!/usr/bin/env python3
"""
Syntax Colorization, Code Folding, and Language Utilities for File Explorer Code Editor.
Pure Python (zero external dependencies) with VS Code Dark+ palette.
"""

import json
import os
import re

# VS Code Dark+ Syntax Palette
SYN_DEFAULT   = (216, 220, 228)
SYN_COMMENT   = (106, 153, 85)
SYN_STRING    = (206, 145, 120)
SYN_NUMBER    = (181, 206, 168)
SYN_KW_CTRL   = (197, 134, 192)  # if, else, for, return, import, try, with...
SYN_KW_DECL   = (86, 156, 214)   # def, class, True, False, None, true, false, null
SYN_FUNC      = (220, 220, 170)  # function / method names & decorators
SYN_BUILTIN   = (78, 201, 176)   # classes, builtins, self, types
SYN_KEY       = (156, 220, 254)  # JSON object keys, INI keys, shell vars
SYN_BRACE     = (252, 205, 74)   # { }
SYN_BRACKET   = (96, 205, 255)   # [ ] ( )
SYN_PUNCT     = (170, 176, 186)  # : , = . ;
SYN_ERROR     = (255, 102, 102)

PY_KW_CTRL = {
    "if", "elif", "else", "for", "while", "break", "continue", "pass",
    "return", "yield", "import", "from", "as", "try", "except", "finally",
    "raise", "with", "assert", "async", "await", "match", "case",
}
PY_KW_DECL = {
    "def", "class", "lambda", "in", "not", "and", "or", "is", "del",
    "global", "nonlocal", "True", "False", "None",
}
PY_BUILTINS = {
    "self", "cls", "print", "len", "range", "enumerate", "zip", "map",
    "filter", "sorted", "reversed", "min", "max", "sum", "abs", "round",
    "int", "float", "str", "bool", "list", "dict", "set", "tuple", "bytes",
    "bytearray", "open", "type", "isinstance", "issubclass", "hasattr",
    "getattr", "setattr", "super", "object", "Exception", "OSError",
    "ValueError", "TypeError", "KeyError", "IndexError", "RuntimeError",
}

SH_KEYWORDS = {
    "if", "then", "else", "elif", "fi", "for", "in", "do", "done",
    "while", "until", "case", "esac", "function", "export", "local",
    "unset", "return", "exit", "shift", "echo", "cd", "pwd", "mkdir",
    "rm", "cp", "mv", "chmod", "chown", "pkill", "kill", "set", "true", "false",
}

C_KEYWORDS = {
    "if", "else", "for", "while", "do", "switch", "case", "default",
    "break", "continue", "return", "struct", "enum", "typedef", "union",
    "const", "static", "extern", "volatile", "void", "int", "char",
    "float", "double", "long", "short", "unsigned", "signed", "bool",
    "true", "false", "NULL", "nullptr", "class", "public", "private",
    "function", "let", "var", "async", "await", "import", "export", "new",
    "try", "catch", "finally", "throw", "null", "undefined",
}

_NUM_RE = re.compile(r"^(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*")


def detect_language(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        return "python"
    if ext == ".json":
        return "json"
    if ext in (".sh", ".bash", ".zsh"):
        return "shell"
    if ext in (".ini", ".cfg", ".conf", ".service", ".rules", ".gptk", ".inf", ".toml", ".yaml", ".yml"):
        return "ini"
    if ext in (".c", ".h", ".cpp", ".hpp", ".js", ".ts", ".css", ".java", ".go", ".rs"):
        return "c"
    return "text"


def lang_badge(lang: str) -> tuple[str, tuple[int, int, int]]:
    return {
        "python": ("PY", (86, 156, 214)),
        "json":   ("JSON", (252, 205, 74)),
        "shell":  ("SH", (108, 203, 95)),
        "ini":    ("CFG", (196, 152, 255)),
        "c":      ("CODE", (78, 201, 176)),
        "text":   ("TXT", (160, 166, 176)),
    }.get(lang, ("TXT", (160, 166, 176)))


def _merge_spans(spans: list[tuple[str, tuple[int, int, int]]]) -> list[tuple[str, tuple[int, int, int]]]:
    if not spans:
        return []
    out = []
    cur_t, cur_c = spans[0]
    for t, c in spans[1:]:
        if c == cur_c:
            cur_t += t
        else:
            out.append((cur_t, cur_c))
            cur_t, cur_c = t, c
    out.append((cur_t, cur_c))
    return out


def _scan_quoted(line: str, i: int, quote: str) -> int:
    n = len(line)
    i += len(quote)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if line.startswith(quote, i):
            return i + len(quote)
        i += 1
    return n


def tokenize_python_line(line: str, in_ml: str = "") -> tuple[list[tuple[str, tuple[int, int, int]]], str]:
    spans = []
    n = len(line)
    i = 0

    # Continue multi-line triple-quoted string
    if in_ml:
        idx = line.find(in_ml, 0)
        if idx == -1:
            return ([(line, SYN_STRING)] if line else []), in_ml
        end = idx + 3
        spans.append((line[:end], SYN_STRING))
        i = end
        in_ml = ""

    prev_kw = ""
    while i < n:
        ch = line[i]
        if ch in " \t":
            j = i + 1
            while j < n and line[j] in " \t":
                j += 1
            spans.append((line[i:j], SYN_DEFAULT))
            i = j
            continue

        if ch == "#":
            spans.append((line[i:], SYN_COMMENT))
            break

        if ch == "@":
            j = i + 1
            while j < n and (line[j].isalnum() or line[j] in "_."):
                j += 1
            spans.append((line[i:j], SYN_FUNC))
            i = j
            prev_kw = ""
            continue

        # String prefix (f, r, b, u, fr, rf, br, rb) + quote
        str_start = i
        q_pos = i
        if ch in "fFrRbBuU":
            if i + 1 < n and line[i + 1] in ("'", '"'):
                q_pos = i + 1
            elif i + 2 < n and line[i + 1] in "fFrRbBuU" and line[i + 2] in ("'", '"'):
                q_pos = i + 2
        if q_pos < n and line[q_pos] in ("'", '"'):
            q = line[q_pos]
            if line[q_pos:q_pos + 3] == q * 3:
                triple = q * 3
                end_idx = line.find(triple, q_pos + 3)
                if end_idx == -1:
                    spans.append((line[str_start:], SYN_STRING))
                    return _merge_spans(spans), triple
                end = end_idx + 3
                spans.append((line[str_start:end], SYN_STRING))
                i = end
                prev_kw = ""
                continue
            else:
                end = _scan_quoted(line, q_pos, q)
                spans.append((line[str_start:end], SYN_STRING))
                i = end
                prev_kw = ""
                continue

        # Number
        if ch.isdigit() or (ch == "." and i + 1 < n and line[i + 1].isdigit()):
            m = _NUM_RE.match(line[i:])
            if m:
                spans.append((m.group(0), SYN_NUMBER))
                i += len(m.group(0))
                prev_kw = ""
                continue

        # Identifier / keyword / function call
        m = _IDENT_RE.match(line[i:])
        if m:
            word = m.group(0)
            nxt_i = i + len(word)
            if prev_kw == "def":
                col = SYN_FUNC
            elif prev_kw == "class":
                col = SYN_BUILTIN
            elif word in PY_KW_CTRL:
                col = SYN_KW_CTRL
            elif word in PY_KW_DECL:
                col = SYN_KW_DECL
            elif word in PY_BUILTINS:
                col = SYN_BUILTIN
            elif nxt_i < n and line[nxt_i] == "(":
                col = SYN_FUNC
            else:
                col = SYN_DEFAULT
            spans.append((word, col))
            prev_kw = word if word in ("def", "class") else ""
            i = nxt_i
            continue

        # Brackets & punctuation
        if ch in "{}":
            spans.append((ch, SYN_BRACE))
        elif ch in "[]()":
            spans.append((ch, SYN_BRACKET))
        elif ch in ":,=+-*/%<>!&|^~.;":
            spans.append((ch, SYN_PUNCT))
        else:
            spans.append((ch, SYN_DEFAULT))
        prev_kw = ""
        i += 1

    return _merge_spans(spans), in_ml


def tokenize_json_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    spans = []
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch in " \t":
            j = i + 1
            while j < n and line[j] in " \t":
                j += 1
            spans.append((line[i:j], SYN_DEFAULT))
            i = j
            continue

        if ch == '"':
            end = _scan_quoted(line, i, '"')
            # Look ahead past spaces for ':' -> JSON property key!
            k = end
            while k < n and line[k] in " \t":
                k += 1
            is_key = (k < n and line[k] == ":")
            spans.append((line[i:end], SYN_KEY if is_key else SYN_STRING))
            i = end
            continue

        if ch in "-0123456789":
            m = _NUM_RE.match(line[i:])
            if m:
                spans.append((m.group(0), SYN_NUMBER))
                i += len(m.group(0))
                continue

        if ch in "{}":
            spans.append((ch, SYN_BRACE))
            i += 1
            continue

        if ch in "[]":
            spans.append((ch, SYN_BRACKET))
            i += 1
            continue

        if ch in ":,":
            spans.append((ch, SYN_PUNCT))
            i += 1
            continue

        m = _IDENT_RE.match(line[i:])
        if m:
            word = m.group(0)
            col = SYN_KW_DECL if word in ("true", "false", "null") else SYN_ERROR
            spans.append((word, col))
            i += len(word)
            continue

        spans.append((ch, SYN_ERROR))
        i += 1

    return _merge_spans(spans)


def tokenize_shell_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    spans = []
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch in " \t":
            j = i + 1
            while j < n and line[j] in " \t":
                j += 1
            spans.append((line[i:j], SYN_DEFAULT))
            i = j
            continue
        if ch == "#":
            spans.append((line[i:], SYN_COMMENT))
            break
        if ch in ('"', "'"):
            end = _scan_quoted(line, i, ch)
            spans.append((line[i:end], SYN_STRING))
            i = end
            continue
        if ch == "$":
            j = i + 1
            if j < n and line[j] in "{(":
                close = "}" if line[j] == "{" else ")"
                k = line.find(close, j + 1)
                j = (k + 1) if k != -1 else n
            else:
                while j < n and (line[j].isalnum() or line[j] in "_?@*#0123456789"):
                    j += 1
            spans.append((line[i:j], SYN_KEY))
            i = j
            continue
        m = _IDENT_RE.match(line[i:])
        if m:
            w = m.group(0)
            spans.append((w, SYN_KW_CTRL if w in SH_KEYWORDS else SYN_DEFAULT))
            i += len(w)
            continue
        if ch.isdigit():
            m = _NUM_RE.match(line[i:])
            if m:
                spans.append((m.group(0), SYN_NUMBER))
                i += len(m.group(0))
                continue
        spans.append((ch, SYN_PUNCT if ch in "=|&;<>()[]{}" else SYN_DEFAULT))
        i += 1
    return _merge_spans(spans)


def tokenize_ini_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    s = line.lstrip()
    if s.startswith("#") or s.startswith(";"):
        return [(line, SYN_COMMENT)]
    if s.startswith("[") and "]" in s:
        return [(line, SYN_BRACE)]
    if "=" in line:
        idx = line.index("=")
        k, v = line[:idx], line[idx + 1:]
        v_str = v.strip()
        if v_str.lower() in ("true", "false", "yes", "no", "on", "off"):
            vcol = SYN_KW_DECL
        elif v_str and _NUM_RE.fullmatch(v_str):
            vcol = SYN_NUMBER
        elif v_str.startswith('"') or v_str.startswith("'"):
            vcol = SYN_STRING
        else:
            vcol = SYN_DEFAULT
        return _merge_spans([(k, SYN_KEY), ("=", SYN_PUNCT), (v, vcol)])
    if ":" in line:
        idx = line.index(":")
        return _merge_spans([(line[:idx], SYN_KEY), (":", SYN_PUNCT), (line[idx + 1:], SYN_STRING)])
    return [(line, SYN_DEFAULT)] if line else []


def tokenize_c_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    spans = []
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch in " \t":
            j = i + 1
            while j < n and line[j] in " \t":
                j += 1
            spans.append((line[i:j], SYN_DEFAULT))
            i = j
            continue
        if line.startswith("//", i):
            spans.append((line[i:], SYN_COMMENT))
            break
        if ch in ('"', "'", "`"):
            end = _scan_quoted(line, i, ch)
            spans.append((line[i:end], SYN_STRING))
            i = end
            continue
        if ch.isdigit():
            m = _NUM_RE.match(line[i:])
            if m:
                spans.append((m.group(0), SYN_NUMBER))
                i += len(m.group(0))
                continue
        m = _IDENT_RE.match(line[i:])
        if m:
            w = m.group(0)
            nxt = i + len(w)
            if w in C_KEYWORDS:
                col = SYN_KW_CTRL
            elif nxt < n and line[nxt] == "(":
                col = SYN_FUNC
            else:
                col = SYN_DEFAULT
            spans.append((w, col))
            i = nxt
            continue
        if ch in "{}":
            spans.append((ch, SYN_BRACE))
        elif ch in "[]()":
            spans.append((ch, SYN_BRACKET))
        elif ch in ":,=+-*/%<>!&|^~.;":
            spans.append((ch, SYN_PUNCT))
        else:
            spans.append((ch, SYN_DEFAULT))
        i += 1
    return _merge_spans(spans)


def tokenize_all_lines(lines: list[str], lang: str) -> list[list[tuple[str, tuple[int, int, int]]]]:
    out = []
    if lang == "python":
        in_ml = ""
        for ln in lines:
            sp, in_ml = tokenize_python_line(ln, in_ml)
            out.append(sp)
    elif lang == "json":
        for ln in lines:
            out.append(tokenize_json_line(ln))
    elif lang == "shell":
        for ln in lines:
            out.append(tokenize_shell_line(ln))
    elif lang == "ini":
        for ln in lines:
            out.append(tokenize_ini_line(ln))
    elif lang == "c":
        for ln in lines:
            out.append(tokenize_c_line(ln))
    else:
        for ln in lines:
            out.append([(ln, SYN_DEFAULT)] if ln else [])
    return out


# ---------------------------------------------------------------------------
# Code Folding Analyzer (Indentation + Brace/Bracket Matching)
# ---------------------------------------------------------------------------
def _compute_brace_folds(lines: list[str], pairs: str = "{}[]", skip_comments: str = "") -> dict[int, int]:
    """Match multi-line { ... } and [ ... ] ignoring string literals & comments."""
    opens = {pairs[i]: pairs[i + 1] for i in range(0, len(pairs), 2)}
    closes = {pairs[i + 1]: pairs[i] for i in range(0, len(pairs), 2)}
    stack = []  # (char, line_idx)
    folds = {}

    for li, line in enumerate(lines):
        n = len(line)
        i = 0
        while i < n:
            ch = line[i]
            if skip_comments and line.startswith(skip_comments, i):
                break
            if ch in ('"', "'"):
                i = _scan_quoted(line, i, ch)
                continue
            if ch in opens:
                stack.append((ch, li))
            elif ch in closes:
                want = closes[ch]
                # Pop back to matching opener
                for si in range(len(stack) - 1, -1, -1):
                    if stack[si][0] == want:
                        _, start_li = stack[si]
                        del stack[si:]
                        if li > start_li:
                            # Prefer widest range starting on start_li
                            if start_li not in folds or li > folds[start_li]:
                                folds[start_li] = li
                        break
            i += 1
    return folds


def _line_indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def compute_fold_ranges(lines: list[str], lang: str) -> dict[int, int]:
    """Compute foldable block ranges {start_line: end_line} (inclusive)."""
    n = len(lines)
    if n < 2:
        return {}

    if lang == "json":
        return _compute_brace_folds(lines, "{}[]", "")

    if lang == "c":
        return _compute_brace_folds(lines, "{}[]", "//")

    if lang == "ini":
        folds = {}
        sec_starts = [i for i, ln in enumerate(lines) if ln.lstrip().startswith("[") and "]" in ln]
        for idx, st in enumerate(sec_starts):
            end = (sec_starts[idx + 1] - 1) if idx + 1 < len(sec_starts) else (n - 1)
            while end > st and not lines[end].strip():
                end -= 1
            if end > st:
                folds[st] = end
        return folds

    if lang == "python":
        folds = _compute_brace_folds(lines, "{}[]()", "#")
        # Also compute Python indentation-based blocks (def, class, if, for, while, try, with, etc.)
        non_empty = []
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s and not s.startswith("#"):
                non_empty.append((i, _line_indent(ln), s))

        m = len(non_empty)
        for pos in range(m - 1):
            li, ind, s = non_empty[pos]
            next_li, next_ind, _ = non_empty[pos + 1]
            if next_ind > ind:
                # Find last line belonging to this indented block
                last_li = next_li
                for k in range(pos + 2, m):
                    kli, kind, _ = non_empty[k]
                    if kind <= ind:
                        break
                    last_li = kli
                if last_li > li:
                    if li not in folds or last_li > folds[li]:
                        folds[li] = last_li
        return folds

    # Shell / generic indentation or brace fallback
    folds = _compute_brace_folds(lines, "{}", "#")
    if not folds:
        # Basic indent fold for YAML/generic structured text
        non_empty = [(i, _line_indent(ln)) for i, ln in enumerate(lines) if ln.strip() and not ln.lstrip().startswith("#")]
        for pos in range(len(non_empty) - 1):
            li, ind = non_empty[pos]
            if non_empty[pos + 1][1] > ind:
                last_li = non_empty[pos + 1][0]
                for k in range(pos + 2, len(non_empty)):
                    if non_empty[k][1] <= ind:
                        break
                    last_li = non_empty[k][0]
                if last_li > li:
                    folds[li] = last_li
    return folds


def build_visible_rows(total_lines: int, fold_ranges: dict[int, int], folded_starts: set[int]) -> list[tuple[int, int]]:
    """
    Returns ordered visible rows as (line_idx, hidden_line_count).
    hidden_line_count > 0 means line_idx is currently folded and hides that many lines below it.
    """
    rows = []
    i = 0
    while i < total_lines:
        if i in folded_starts and i in fold_ranges:
            end = min(total_lines - 1, fold_ranges[i])
            hidden = max(0, end - i)
            rows.append((i, hidden))
            i = end + 1
        else:
            rows.append((i, 0))
            i += 1
    return rows


def find_enclosing_fold(line_idx: int, fold_ranges: dict[int, int]) -> int:
    """Return line_idx if it starts a fold, else the innermost enclosing fold start, or -1."""
    if line_idx in fold_ranges:
        return line_idx
    best_st = -1
    best_span = 10**9
    for st, en in fold_ranges.items():
        if st <= line_idx <= en:
            span = en - st
            if span < best_span:
                best_span = span
                best_st = st
    return best_st


def format_and_validate_json(lines: list[str]) -> tuple[bool, list[str], str, int]:
    """
    Validate & pretty-print JSON.
    Returns (ok, formatted_lines, message, error_line_0based_or_neg1).
    """
    raw = "\n".join(lines)
    try:
        obj = json.loads(raw)
        pretty = json.dumps(obj, indent=2, ensure_ascii=False)
        return True, pretty.split("\n"), "Valid JSON (formatted)", -1
    except json.JSONDecodeError as exc:
        err_line = max(0, exc.lineno - 1)
        return False, lines, f"JSON Error Ln {exc.lineno}, Col {exc.colno}: {exc.msg}", err_line
