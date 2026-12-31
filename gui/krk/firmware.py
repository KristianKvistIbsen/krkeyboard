"""Turns a setup into QMK source, and compiles it."""

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from . import settings

GUI = Path(__file__).resolve().parent.parent
REPO = GUI.parent
DEPS = GUI / ".deps"
QMK = DEPS / "qmk_firmware"
KEYMAP = "krkeys"
KEYMAP_DIR = REPO / "keymaps" / KEYMAP
SETUP_FILE = KEYMAP_DIR / "setup.json"
UF2 = GUI / "build" / "krkeyboard.uf2"
WRITTEN_FILE = GUI / "build" / "last_written.json"
KEYBOARD_FILES = ("config.h", "keyboard.json", "mcuconf.h", "rules.mk")

NOTICE = "// Made by the GUI in gui/. Change it there: this file is overwritten.\n"

RULES_MK = "# Made by the GUI in gui/. Change it there: this file is overwritten.\nENCODER_MAP_ENABLE = yes\n"

KEYMAP_C = (
    NOTICE
    + """#include QMK_KEYBOARD_H

enum custom_keycodes {
    MS_SCRL = SAFE_RANGE,  // Ball scrolls
    MS_ZOOM,               // Ball zooms (Ctrl + scroll)
    MS_SLOW,               // Ball moves the pointer slowly
};

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
@KEYMAPS@
};

// The dial is wired so that turning it right counts as counter-clockwise.
const uint16_t PROGMEM encoder_map[][NUM_ENCODERS][NUM_DIRECTIONS] = {
@DIAL@
};

static bool scroll_mode = false;
static bool zoom_mode   = false;
static bool slow_mode   = false;

static void update_mode(bool *mode, bool pressed, bool toggle) {
    if (!toggle) {
        *mode = pressed;
    } else if (pressed) {
        *mode = !*mode;
    }
}

bool process_record_user(uint16_t keycode, keyrecord_t *record) {
    const bool pressed = record->event.pressed;
    switch (keycode) {
        case MS_SCRL:
            update_mode(&scroll_mode, pressed, @SCROLL_TOGGLE@);
            return false;
        case MS_ZOOM: {
            const bool before = zoom_mode;
            update_mode(&zoom_mode, pressed, @ZOOM_TOGGLE@);
            if (zoom_mode && !before) {
                register_code(KC_LCTL);
            } else if (!zoom_mode && before) {
                unregister_code(KC_LCTL);
            }
            return false;
        }
        case MS_SLOW:
            update_mode(&slow_mode, pressed, @SLOW_TOGGLE@);
            return false;
    }
    return true;
}

// Adds movement to an accumulator and takes out the whole steps, so that the
// fraction left over counts towards the next report.
static int8_t take_steps(int32_t *accum, int32_t amount, int32_t divisor) {
    *accum += amount;
    int32_t steps = *accum / divisor;
    if (steps > 127) steps = 127;
    if (steps < -127) steps = -127;
    *accum -= steps * divisor;
    return steps;
}

// 100% scroll speed is one step per 8 counts at 2000 CPI. Scaling with the CPI
// keeps the scroll speed the same when the pointer speed changes.
#define SCROLL_DIVISOR ((int32_t)PMW33XX_CPI * 2 / 5)

report_mouse_t pointing_device_task_user(report_mouse_t mouse_report) {
    static int32_t scroll_v = 0, scroll_h = 0, slow_x = 0, slow_y = 0;

    if (scroll_mode || zoom_mode) {
        const int32_t speed = zoom_mode ? @ZOOM_PERCENT@ : @SCROLL_PERCENT@;

        mouse_report.v = @V_SIGN@take_steps(&scroll_v, mouse_report.y * speed, SCROLL_DIVISOR);
        mouse_report.h = @H_SIGN@take_steps(&scroll_h, mouse_report.x * speed, SCROLL_DIVISOR);
        mouse_report.x = 0;
        mouse_report.y = 0;
    } else if (slow_mode) {
        mouse_report.x = take_steps(&slow_x, mouse_report.x * @SLOW_PERCENT@, 100);
        mouse_report.y = take_steps(&slow_y, mouse_report.y * @SLOW_PERCENT@, 100);
    } else {
        scroll_v = scroll_h = slow_x = slow_y = 0;
    }

    return mouse_report;
}
"""
)


def keymap_c(setup):
    def layer_c(number, keys):
        def row(names):
            return "        " + ", ".join(keys[name] for name in names)

        rows = [
            [f"0,{c}" for c in range(1, 6)],
            [f"1,{c}" for c in range(1, 6)],
            [f"2,{c}" for c in range(6)],
            ["3,3", "3,4"],
            [f"4,{c}" for c in range(6)],
        ]
        body = ",\n".join(row(names) for names in rows)
        return f"    [{number}] = LAYOUT(\n{body}\n    )"

    layers, ball = setup["layers"], setup["ball"]
    parts = {
        "KEYMAPS": ",\n".join(layer_c(i, layer["keys"]) for i, layer in enumerate(layers)),
        "DIAL": ",\n".join(
            f"    [{i}] = {{ ENCODER_CCW_CW({layer['dial']['right']}, {layer['dial']['left']}) }}"
            for i, layer in enumerate(layers)
        ),
        "SCROLL_TOGGLE": str(ball["scroll_toggle"]).lower(),
        "ZOOM_TOGGLE": str(ball["zoom_toggle"]).lower(),
        "SLOW_TOGGLE": str(ball["slow_toggle"]).lower(),
        "SCROLL_PERCENT": str(ball["scroll_percent"]),
        "ZOOM_PERCENT": str(ball["zoom_percent"]),
        "SLOW_PERCENT": str(ball["slow_percent"]),
        "V_SIGN": "" if ball["reverse_scroll_v"] else "-",
        "H_SIGN": "-" if ball["reverse_scroll_h"] else "",
    }
    return re.sub(r"@([A-Z_]+)@", lambda m: parts[m[1]], KEYMAP_C)


def config_h(setup):
    ball = setup["ball"]
    lines = [
        NOTICE + "#pragma once\n",
        f"#define PMW33XX_CPI {ball['pointer_cpi']}\n",
        "// These replace the values in the keyboard's own config.h.",
        "#undef ROTATIONAL_TRANSFORM_ANGLE",
        f"#define ROTATIONAL_TRANSFORM_ANGLE {ball['angle']}",
        "#undef POINTING_DEVICE_INVERT_X",
        "#undef POINTING_DEVICE_INVERT_Y",
    ]
    lines += [f"#define POINTING_DEVICE_INVERT_{a}" for a in "XY" if ball[f"invert_{a.lower()}"]]
    return "\n".join(lines) + "\n"


def write_source(setup):
    directory = KEYMAP_DIR
    settings.check(setup)
    settings.write_atomic(directory / "keymap.c", keymap_c(setup))
    settings.write_atomic(directory / "config.h", config_h(setup))
    settings.write_atomic(directory / "rules.mk", RULES_MK)


class BuildError(Exception):
    def __init__(self, message, log=""):
        super().__init__(message)
        self.log = log


def missing_tools():
    needed = [QMK / "Makefile", DEPS / "toolchain/bin/arm-none-eabi-gcc", DEPS / "venv/bin/qmk"]
    return [path.name for path in needed if not path.exists()]


def explain(log):
    """The compiler's first real complaint, without its noise."""
    log = re.sub(r"\x1b\[[0-9;]*[mK]", "", log)
    if match := re.search(r"error: ['‘](\w+)['’] undeclared", log):
        return f"QMK doesn't know the code {match[1]}."
    if match := re.search(r"error: (.+)", log):
        return match[1]
    return "The firmware didn't compile."


_building = threading.Lock()


def build(setup, output=UF2):
    """Compile a setup and return the path of the firmware file."""
    # A cancelled build runs to its end; the next one must not share its files.
    with _building:
        return _build(setup, output)


def _build(setup, output):
    if missing := missing_tools():
        raise BuildError(f"Missing {', '.join(missing)}. Run gui/setup.sh first.")
    write_source(setup)

    # QMK compiles keyboards inside its own tree, so give it a fresh copy.
    target = QMK / "keyboards" / "krkeyboard"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for name in KEYBOARD_FILES:
        shutil.copy(REPO / name, target)
    shutil.copytree(KEYMAP_DIR, target / "keymaps" / KEYMAP)

    built = QMK / f"krkeyboard_{KEYMAP}.uf2"
    built.unlink(missing_ok=True)
    env = os.environ | {
        "PATH": f"{DEPS / 'venv/bin'}:{DEPS / 'toolchain/bin'}:{os.environ['PATH']}",
        "QMK_HOME": str(QMK),
        "SKIP_GIT": "yes",
    }
    result = subprocess.run(
        ["make", f"-j{os.cpu_count() or 2}", f"krkeyboard:{KEYMAP}"],
        cwd=QMK, env=env, text=True, errors="replace",
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )  # fmt: skip
    if result.returncode or not built.exists():
        raise BuildError(explain(result.stdout), result.stdout)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(built, output)
    return output
