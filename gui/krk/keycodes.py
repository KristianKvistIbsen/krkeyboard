"""The functions a button can have, and how QMK codes are shown to people."""

import re

# Handled by the generated keymap.c rather than by QMK itself.
SCROLL, ZOOM, SLOW = "MS_SCRL", "MS_ZOOM", "MS_SLOW"

NONE, TRANSPARENT = "KC_NO", "KC_TRNS"


def _numbered(prefix, label, numbers):
    return [(f"{prefix}{n}", f"{label}{n}", "") for n in numbers]


# category -> [(QMK code, label, extra search words)]
CATALOG = {
    "Trackball": [
        (SCROLL, "Scroll with ball", "pan wheel"),
        (ZOOM, "Zoom with ball", "ctrl wheel"),
        (SLOW, "Slow pointer", "precision sniper speed"),
    ],
    "Mouse": [
        ("MS_BTN1", "Left click", "lmb button 1"),
        ("MS_BTN2", "Right click", "rmb button 2"),
        ("MS_BTN3", "Middle click", "mmb button 3"),
        ("MS_BTN4", "Mouse button 4", "back"),
        ("MS_BTN5", "Mouse button 5", "forward"),
        ("MS_WHLU", "Wheel up", "scroll"),
        ("MS_WHLD", "Wheel down", "scroll"),
        ("MS_WHLL", "Wheel left", "scroll"),
        ("MS_WHLR", "Wheel right", "scroll"),
    ],
    "Shortcuts": [
        ("LCTL(KC_C)", "Copy", "ctrl c"),
        ("LCTL(KC_V)", "Paste", "ctrl v"),
        ("LCTL(KC_X)", "Cut", "ctrl x"),
        ("LCTL(KC_Z)", "Undo", "ctrl z"),
        ("LCTL(LSFT(KC_Z))", "Redo", "ctrl shift z"),
        ("LCTL(KC_A)", "Select all", "ctrl a"),
        ("LCTL(KC_S)", "Save", "ctrl s"),
        ("LCTL(KC_F)", "Find", "ctrl f"),
        ("LALT(KC_TAB)", "Switch window", "alt tab"),
        ("LCTL(KC_TAB)", "Next tab", "ctrl tab"),
        ("LCTL(LSFT(KC_TAB))", "Previous tab", "ctrl shift tab"),
        ("LCTL(KC_T)", "New tab", "ctrl t"),
        ("LCTL(KC_W)", "Close tab", "ctrl w"),
    ],
    "Media and browser": [
        ("KC_VOLU", "Volume up", "louder"),
        ("KC_VOLD", "Volume down", "quieter"),
        ("KC_MUTE", "Mute", "sound"),
        ("KC_MPLY", "Play / pause", "media music"),
        ("KC_MNXT", "Next track", "media music"),
        ("KC_MPRV", "Previous track", "media music"),
        ("KC_BRIU", "Brightness up", "screen"),
        ("KC_BRID", "Brightness down", "screen"),
        ("KC_WWW_BACK", "Browser back", "web"),
        ("KC_WWW_FORWARD", "Browser forward", "web"),
        ("KC_WWW_REFRESH", "Browser refresh", "web reload"),
        ("KC_WWW_HOME", "Browser home", "web"),
        ("KC_CALC", "Calculator", ""),
    ],
    "Editing and arrows": [
        ("KC_ENT", "Enter", "return"),
        ("KC_BSPC", "Backspace", ""),
        ("KC_DEL", "Delete", ""),
        ("KC_ESC", "Escape", ""),
        ("KC_TAB", "Tab", ""),
        ("KC_SPC", "Space", ""),
        ("KC_LEFT", "Left arrow", ""),
        ("KC_RGHT", "Right arrow", ""),
        ("KC_UP", "Up arrow", ""),
        ("KC_DOWN", "Down arrow", ""),
        ("KC_HOME", "Home", ""),
        ("KC_END", "End", ""),
        ("KC_PGUP", "Page up", ""),
        ("KC_PGDN", "Page down", ""),
        ("KC_INS", "Insert", ""),
        ("KC_PSCR", "Print screen", "screenshot"),
        ("KC_CAPS", "Caps lock", ""),
        ("KC_APP", "Menu", "context"),
    ],
    "Modifiers": [
        ("KC_LCTL", "Ctrl", "control"),
        ("KC_LSFT", "Shift", ""),
        ("KC_LALT", "Alt", ""),
        ("KC_LGUI", "Super", "windows gui"),
        ("KC_RCTL", "Right Ctrl", "control"),
        ("KC_RSFT", "Right Shift", ""),
        ("KC_RALT", "AltGr", "right alt"),
        ("KC_RGUI", "Right Super", "windows gui"),
    ],
    "Letters": [(f"KC_{c}", c, "") for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"],
    "Numbers and symbols": _numbered("KC_", "", "1234567890")
    + [
        ("KC_MINS", "-", "minus dash"),
        ("KC_EQL", "=", "equal"),
        ("KC_LBRC", "[", "left bracket å"),
        ("KC_RBRC", "]", "right bracket"),
        ("KC_BSLS", "\\", "backslash"),
        ("KC_NUHS", "ISO #", "non-us hash"),
        ("KC_SCLN", ";", "semicolon æ"),
        ("KC_QUOT", "'", "quote ø"),
        ("KC_GRV", "`", "grave backtick ½"),
        ("KC_COMM", ",", "comma"),
        ("KC_DOT", ".", "period"),
        ("KC_SLSH", "/", "slash"),
        ("KC_NUBS", "ISO \\", "non-us backslash < >"),
    ],
    "Function keys": _numbered("KC_F", "F", range(1, 25)),
    "Number pad": _numbered("KC_P", "Pad ", "1234567890")
    + [
        ("KC_PSLS", "Pad /", "divide"),
        ("KC_PAST", "Pad *", "multiply"),
        ("KC_PMNS", "Pad -", "minus"),
        ("KC_PPLS", "Pad +", "plus"),
        ("KC_PENT", "Pad Enter", ""),
        ("KC_PDOT", "Pad .", "decimal"),
        ("KC_NUM", "Num lock", ""),
    ],
    "Other": [
        (NONE, "Nothing", "none disabled empty off"),
        (TRANSPARENT, "Same as layer below", "transparent"),
        ("QK_BOOT", "Enter write mode", "bootloader flash reset"),
    ],
}

LAYER_LABELS = {
    "MO": "Layer {} while held",
    "TG": "Layer {} on/off",
    "TO": "Go to layer {}",
    "OSL": "Layer {} for one key",
    "TT": "Layer {} hold or tap",
    "DF": "Default layer {}",
}
LAYER_CODE = re.compile(r"\b(MO|TG|TO|OSL|TT|DF)\(\s*(\d+)\s*\)|\bLT\(\s*(\d+)\s*(?=,)")

# Useless on the dial, which only ever taps.
HOLD_ONLY = {SCROLL, ZOOM}

_LABELS = {code: label for items in CATALOG.values() for code, label, _ in items}

MODIFIERS = [("LCTL", "Ctrl"), ("LSFT", "Shift"), ("LALT", "Alt"), ("LGUI", "Super")]
_MOD_CALL = re.compile(r"^(LCTL|LSFT|LALT|LGUI)\((.*)\)$")

MOD_KEYS = {code for code, _, _ in CATALOG["Modifiers"]}


def layer_items(layer_count):
    """Layer functions for every layer above the base one."""
    items = []
    for n in range(layer_count):
        kinds = ("TO",) if n == 0 else ("MO", "TG", "TO", "OSL")
        items += [(f"{k}({n})", LAYER_LABELS[k].format(n + 1), "") for k in kinds]
    return items


def split_mods(code):
    """'LCTL(LSFT(KC_Z))' -> ({'LCTL', 'LSFT'}, 'KC_Z')"""
    mods = set()
    while match := _MOD_CALL.match(code):
        mods.add(match[1])
        code = match[2].strip()
    return mods, code


def join_mods(mods, base):
    for name, _ in reversed(MODIFIERS):
        if name in mods:
            base = f"{name}({base})"
    return base


def takes_mods(base):
    """QMK can only add modifiers to its basic keycodes."""
    return (
        base.startswith(("KC_", "MS_"))
        and base not in (NONE, TRANSPARENT, SCROLL, ZOOM, SLOW)
        and "(" not in base
    )


def label(code):
    if code in _LABELS:
        return _LABELS[code]
    if match := LAYER_CODE.fullmatch(code):
        return LAYER_LABELS[match[1]].format(int(match[2]) + 1)
    mods, base = split_mods(code)
    if mods:
        names = [text for name, text in MODIFIERS if name in mods]
        return "+".join(names + [label(base)])
    return code


def problem(code, layer_count):
    """Why a code can't go in the keymap, or None. The compiler catches the rest."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_(),| ]*", code):
        return "A QMK code is letters, numbers, _ and brackets, like LCTL(KC_C)."
    depth = 0
    for char in code:
        depth += (char == "(") - (char == ")")
        if depth < 0:
            break
    if depth:
        return "The brackets don't match."
    for match in LAYER_CODE.finditer(code):
        if int(match[2] or match[3]) >= layer_count:
            return f"It uses layer {int(match[2] or match[3]) + 1}, which doesn't exist."
    return None


# Linux key numbers (what the desktop reports) -> QMK codes. These are key
# positions, so capturing a key works whatever language the desktop uses.
EVDEV = {
    1: "KC_ESC", 12: "KC_MINS", 13: "KC_EQL", 14: "KC_BSPC", 15: "KC_TAB",
    26: "KC_LBRC", 27: "KC_RBRC", 28: "KC_ENT", 29: "KC_LCTL", 39: "KC_SCLN",
    40: "KC_QUOT", 41: "KC_GRV", 42: "KC_LSFT", 43: "KC_BSLS", 51: "KC_COMM",
    52: "KC_DOT", 53: "KC_SLSH", 54: "KC_RSFT", 55: "KC_PAST", 56: "KC_LALT",
    57: "KC_SPC", 58: "KC_CAPS", 69: "KC_NUM", 74: "KC_PMNS", 78: "KC_PPLS",
    83: "KC_PDOT", 86: "KC_NUBS", 87: "KC_F11", 88: "KC_F12", 96: "KC_PENT",
    97: "KC_RCTL", 98: "KC_PSLS", 99: "KC_PSCR", 100: "KC_RALT", 102: "KC_HOME",
    103: "KC_UP", 104: "KC_PGUP", 105: "KC_LEFT", 106: "KC_RGHT", 107: "KC_END",
    108: "KC_DOWN", 109: "KC_PGDN", 110: "KC_INS", 111: "KC_DEL", 113: "KC_MUTE",
    114: "KC_VOLD", 115: "KC_VOLU", 125: "KC_LGUI", 126: "KC_RGUI", 127: "KC_APP",
    140: "KC_CALC", 158: "KC_WWW_BACK", 159: "KC_WWW_FORWARD", 163: "KC_MNXT",
    164: "KC_MPLY", 165: "KC_MPRV", 172: "KC_WWW_HOME", 173: "KC_WWW_REFRESH",
    224: "KC_BRID", 225: "KC_BRIU",
}  # fmt: skip
for _start, _keys in ((2, "1234567890"), (16, "QWERTYUIOP"), (30, "ASDFGHJKL"), (44, "ZXCVBNM")):
    EVDEV |= {_start + i: f"KC_{c}" for i, c in enumerate(_keys)}
for _start, _keys in ((71, "789"), (75, "456"), (79, "1230")):
    EVDEV |= {_start + i: f"KC_P{c}" for i, c in enumerate(_keys)}
EVDEV |= {59 + i: f"KC_F{i + 1}" for i in range(10)}
EVDEV |= {183 + i: f"KC_F{i + 13}" for i in range(12)}

# What the symbol keys type on a Danish desktop: QMK names keys by position.
_DANISH = {
    "KC_MINS": "+", "KC_EQL": "´", "KC_LBRC": "Å", "KC_RBRC": "¨", "KC_NUHS": "'",
    "KC_BSLS": "' *", "KC_SCLN": "Æ", "KC_QUOT": "Ø", "KC_GRV": "½", "KC_SLSH": "-",
    "KC_NUBS": "<",
}  # fmt: skip


def use_danish_labels():
    _LABELS.update(_DANISH)
    for items in CATALOG.values():
        items[:] = [(code, _DANISH.get(code, text), words) for code, text, words in items]
