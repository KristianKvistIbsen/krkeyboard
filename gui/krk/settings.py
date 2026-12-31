"""The keyboard's setup: what every button does, and how the ball behaves."""

import copy
import json
import os
from pathlib import Path

from . import keycodes

MAX_LAYERS = 8
KEYS = (
    [f"{r},{c}" for r in range(3) for c in range(1, 6)]
    + ["3,3", "3,4"]
    + [f"4,{c}" for c in range(6)]
)
DIAL_PRESS = "2,0"
KEYS.append(DIAL_PRESS)

# (default, lowest, highest, step). The defaults reproduce V8_keymap.
NUMBERS = {
    "pointer_cpi": (2000, 200, 6000, 50),
    "slow_percent": (5, 1, 100, 1),
    "scroll_percent": (100, 10, 400, 5),
    "zoom_percent": (100, 10, 400, 5),
    "angle": (-100, -127, 127, 1),
}
FLAGS = {
    "scroll_toggle": False,
    "zoom_toggle": False,
    "slow_toggle": True,
    "reverse_scroll_v": False,
    "reverse_scroll_h": False,
    "invert_x": False,
    "invert_y": True,
}

_V8_KEYS = {
    "0,1": "KC_WWW_BACK", "0,2": "KC_WWW_FORWARD", "0,3": "KC_F5",
    "0,4": "KC_HOME", "0,5": "KC_END",
    "1,1": "MS_BTN1", "1,2": "MS_BTN2", "1,3": "MS_BTN3",
    "1,4": "LGUI(KC_D)", "1,5": "LGUI(KC_TAB)",
    "2,0": "KC_MPLY", "2,1": "MS_ZOOM", "2,2": "MS_SCRL", "2,3": "KC_BSPC",
    "2,4": "KC_UP", "2,5": "KC_RGHT",
    "3,3": "KC_LEFT", "3,4": "KC_DOWN",
    "4,0": "LALT(KC_TAB)", "4,1": "LCTL(KC_V)", "4,2": "LCTL(KC_C)",
    "4,3": "KC_ENT", "4,4": "KC_DEL", "4,5": "MS_SLOW",
}  # fmt: skip


def v8():
    """The setup in keymaps/V8_keymap/keymap.c."""
    return {
        "layers": [
            {
                "keys": dict(_V8_KEYS),
                "dial": {"left": "KC_VOLD", "right": "KC_VOLU"},
            }
        ],
        "ball": {name: spec[0] for name, spec in NUMBERS.items()} | FLAGS,
    }


def empty_layer():
    t = keycodes.TRANSPARENT
    return {"keys": {key: t for key in KEYS}, "dial": {"left": t, "right": t}}


def remove_layer(setup, index):
    """Drop a layer; buttons that led to it do nothing, later layers move down."""
    del setup["layers"][index]

    def fix(code):
        targets = [int(m[2] or m[3]) for m in keycodes.LAYER_CODE.finditer(code)]
        if index in targets:
            return keycodes.NONE

        def shift(match):
            n = int(match[2] or match[3])
            return match[0].replace(str(n), str(n - 1)) if n > index else match[0]

        return keycodes.LAYER_CODE.sub(shift, code)

    for layer in setup["layers"]:
        for part in (layer["keys"], layer["dial"]):
            for name, code in part.items():
                part[name] = fix(code)


def check(setup):
    """Raise ValueError unless the setup is complete and safe to compile."""
    try:
        layers, ball = setup["layers"], setup["ball"]
        if not 1 <= len(layers) <= MAX_LAYERS:
            raise ValueError(f"There must be 1 to {MAX_LAYERS} layers.")
        for number, layer in enumerate(layers, 1):
            if set(layer["keys"]) != set(KEYS) or set(layer["dial"]) != {"left", "right"}:
                raise ValueError(f"Layer {number} doesn't list every button.")
            for code in [*layer["keys"].values(), *layer["dial"].values()]:
                if why := keycodes.problem(code, len(layers)):
                    raise ValueError(f"Layer {number}, {code}: {why}")
        for name, (_, low, high, step) in NUMBERS.items():
            value = ball[name]
            if type(value) is not int or not low <= value <= high or value % step:
                raise ValueError(f"{name} is {value}; it must be {low} to {high}.")
        for name in FLAGS:
            if type(ball[name]) is not bool:
                raise ValueError(f"{name} must be true or false.")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"The settings are incomplete: {error}") from error


def load(path):
    if not path.exists():
        return v8()
    setup = json.loads(path.read_text())
    check(setup)
    return setup


def write_atomic(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text)
    os.replace(temp, path)


def save(path, setup):
    check(setup)
    write_atomic(path, json.dumps(setup, indent=2) + "\n")


def clone(setup):
    return copy.deepcopy(setup)
