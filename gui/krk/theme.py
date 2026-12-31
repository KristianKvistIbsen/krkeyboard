"""The window's colors, from the current Omarchy theme when there is one."""

import tomllib
from pathlib import Path

from PySide6.QtGui import QColor, QPalette

COLORS = Path.home() / ".local/state/omarchy/current/theme/colors.toml"


def load(path=COLORS):
    colors = {"accent": "#7aa2f7", "background": "#15171a", "foreground": "#d8dadd"}
    try:
        found = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        found = {}
    for name in colors:
        if QColor(str(found.get(name))).isValid():
            colors[name] = found[name]
    # The selected button must stand out from the grey keys on any theme.
    accent = QColor(colors["accent"])
    vivid = accent.hslSaturationF() > 0.3 and 0.25 < accent.lightnessF() < 0.8
    colors["marker"] = colors["accent"] if vivid else "#ff9f1c"
    return colors


def _mix(a, b, amount):
    a, b = QColor(a), QColor(b)
    parts = [round(x + (y - x) * amount) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])]
    return QColor(*parts)


def palette(colors):
    back, front, accent = (QColor(colors[k]) for k in ("background", "foreground", "accent"))
    on_accent = QColor("#000000" if accent.lightnessF() > 0.5 else "#ffffff")
    result = QPalette()
    role = QPalette.ColorRole
    for name, color in {
        role.Window: back, role.WindowText: front,
        role.Base: _mix(back, front, 0.05), role.AlternateBase: _mix(back, front, 0.1),
        role.Text: front, role.Button: _mix(back, front, 0.12), role.ButtonText: front,
        role.ToolTipBase: _mix(back, front, 0.12), role.ToolTipText: front,
        role.PlaceholderText: _mix(back, front, 0.6),
        role.Highlight: accent, role.HighlightedText: on_accent, role.Accent: accent,
    }.items():  # fmt: skip
        result.setColor(name, color)
    for name in (role.WindowText, role.Text, role.ButtonText):
        result.setColor(QPalette.ColorGroup.Disabled, name, _mix(back, front, 0.4))
    return result
