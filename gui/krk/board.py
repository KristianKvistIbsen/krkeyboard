"""The picture of the keyboard, where buttons are picked."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QToolTip, QWidget

from . import keycodes, settings

# Centers in the units of CAD/V8/keymap.png, seen from above, cable at the top.
KEY_POS = {
    "0,1": (252, 90), "0,2": (315, 87), "0,3": (375, 77), "0,4": (436, 77), "0,5": (506, 104),
    "1,1": (258, 148), "1,2": (321, 144), "1,3": (381, 132), "1,4": (442, 132), "1,5": (512, 159),
    "2,1": (264, 206), "2,2": (327, 201), "2,3": (387, 187), "2,4": (448, 187), "2,5": (518, 214),
    "3,3": (393, 242), "3,4": (454, 242),
    "4,0": (115, 266), "4,1": (106, 340), "4,2": (150, 402),
    "4,3": (236, 422), "4,4": (308, 367), "4,5": (300, 272),
}  # fmt: skip
BALL, BALL_R = (210, 315), 47
DIAL, DIAL_R = (178, 232), 22
KEY = 50
BOUNDS = QRectF(54, 34, 516, 440)

BALL_ID, DIAL_LEFT, DIAL_RIGHT = "ball", "left", "right"


def _angle(name):
    row = int(name[0])
    if row < 4:
        return -4
    x, y = KEY_POS[name]
    # Thumb keys face the ball. A square looks the same every quarter turn.
    angle = math.degrees(math.atan2(y - BALL[1], x - BALL[0]))
    return (angle + 45) % 90 - 45


def _shapes():
    shapes = {}
    for name, (x, y) in KEY_POS.items():
        path = QPainterPath()
        path.addRoundedRect(QRectF(-KEY / 2, -KEY / 2, KEY, KEY), 6, 6)
        shapes[name] = QTransform().translate(x, y).rotate(_angle(name)).map(path)
    ball, dial = QPainterPath(), QPainterPath()
    ball.addEllipse(QPointF(*BALL), BALL_R, BALL_R)
    dial.addEllipse(QPointF(*DIAL), DIAL_R, DIAL_R)
    shapes[BALL_ID], shapes[settings.DIAL_PRESS] = ball, dial
    # The two turning directions, beside the dial, clear of the keys.
    for name, (x, y) in ((DIAL_LEFT, (138, 198)), (DIAL_RIGHT, (196, 188))):
        path = QPainterPath()
        path.addEllipse(QPointF(x, y), 16, 16)
        shapes[name] = path
    return shapes


SHAPES = _shapes()


def _body():
    body = QPainterPath()
    body.setFillRule(Qt.FillRule.WindingFill)
    for name, (x, y) in KEY_POS.items():
        if name[0] != "4":
            part = QPainterPath()
            part.addRoundedRect(QRectF(x - 40, y - 40, 80, 80), 16, 16)
            body = body.united(part)
    part = QPainterPath()
    part.addEllipse(QPointF(*BALL), 150, 150)
    return body.united(part)


BODY = _body()


def describe(name):
    return {
        BALL_ID: "Ball",
        DIAL_LEFT: "Dial, turn left",
        DIAL_RIGHT: "Dial, turn right",
        settings.DIAL_PRESS: "Dial, press",
    }.get(name) or (f"Thumb button {name[2]}" if name[0] == "4" else f"Button {name[0]}{name[2]}")


def get_code(layer, name):
    return layer["dial"][name] if name in (DIAL_LEFT, DIAL_RIGHT) else layer["keys"][name]


def set_code(layer, name, code):
    layer["dial" if name in (DIAL_LEFT, DIAL_RIGHT) else "keys"][name] = code


class Board(QWidget):
    picked = Signal(str)

    def __init__(self, marker):
        super().__init__()
        self.marker = QColor(marker)
        self.layers, self.layer, self.selected, self.hover = [], 0, "4,3", None
        self.setMouseTracking(True)
        self.setMinimumSize(440, 380)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Keyboard")

    def show_setup(self, setup, layer, selected):
        self.layers, self.layer, self.selected = setup["layers"], layer, selected
        self.update()

    def _view(self):
        scale = min(self.width() / BOUNDS.width(), self.height() / BOUNDS.height())
        view = QTransform().translate(self.width() / 2, self.height() / 2).scale(scale, scale)
        return view.translate(-BOUNDS.center().x(), -BOUNDS.center().y())

    def center_of(self, name):
        """Where a part is in the widget, in pixels."""
        return self._view().map(SHAPES[name].boundingRect().center()).toPoint()

    def _at(self, position):
        point = self._view().inverted()[0].map(QPointF(position))
        return next((n for n, shape in SHAPES.items() if shape.contains(point)), None)

    def mouseMoveEvent(self, event):
        name = self._at(event.position())
        if name != self.hover:
            self.hover = name
            self.setCursor(Qt.CursorShape.PointingHandCursor if name else Qt.CursorShape.ArrowCursor)
            text = ""
            if name and name != BALL_ID:
                text = f"{describe(name)}: {keycodes.label(get_code(self.layers[self.layer], name))}"
            QToolTip.showText(event.globalPosition().toPoint(), text, self)
            self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (name := self._at(event.position())):
            self.picked.emit(name)

    def keyPressEvent(self, event):
        way = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }.get(event.key())  # fmt: skip
        if not way:
            return super().keyPressEvent(event)
        here = SHAPES[self.selected].boundingRect().center()
        best = None
        for name, shape in SHAPES.items():
            step = shape.boundingRect().center() - here
            along = step.x() * way[0] + step.y() * way[1]
            across = abs(step.x() * way[1]) + abs(step.y() * way[0])
            if along > 8 and across < along * 1.5 and (best is None or along + 2 * across < best[0]):
                best = (along + 2 * across, name)
        if best:
            self.picked.emit(best[1])

    def _text(self, name):
        """The button's label, and whether it comes from a layer below."""
        index = self.layer
        code = get_code(self.layers[index], name)
        while code == keycodes.TRANSPARENT and index > 0:
            index -= 1
            code = get_code(self.layers[index], name)
        return ("" if code == keycodes.NONE else keycodes.label(code)), index != self.layer

    def paintEvent(self, event):
        if not self.layers:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setTransform(self._view())
        painter.setPen(QPen(QColor("#3a3d40"), 1.5))
        painter.setBrush(QColor("#1d1f21"))
        painter.drawPath(BODY)

        for name, shape in SHAPES.items():
            on_key = name in KEY_POS
            fill = QColor("#b4b6b8" if on_key else "#2c2f32")
            if name == self.hover:
                fill = fill.lighter(112 if on_key else 140)
            painter.setBrush(fill)
            selected = name == self.selected
            painter.setPen(QPen(self.marker, 4) if selected else QPen(QColor("#55595d"), 1))
            painter.drawPath(shape)

            box = shape.boundingRect()
            if name == BALL_ID:
                self._draw_text(painter, box.adjusted(10, 10, -10, -10), "Ball", "#e4e6e8", 13)
            elif name in (DIAL_LEFT, DIAL_RIGHT):
                self._draw_text(painter, box, "↺" if name == DIAL_LEFT else "↻", "#e4e6e8", 17)
            elif name == settings.DIAL_PRESS:
                self._draw_text(painter, box, "Dial", "#e4e6e8", 11)
            else:
                text, inherited = self._text(name)
                center = box.center()
                side = QRectF(center.x() - 23, center.y() - 23, 46, 46)
                self._draw_text(painter, side, text, "#5d6165" if inherited else "#111315", 11)

    @staticmethod
    def _draw_text(painter, box, text, color, size):
        """Wrap a label into a box, shrinking it until it fits."""
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        text = text.replace("+", "+\u200b")
        font = QFont(painter.font())
        for pixels in range(size, 5, -1):
            font.setPixelSize(pixels)
            painter.setFont(font)
            fits = painter.boundingRect(box, flags, text)
            if fits.width() <= box.width() and fits.height() <= box.height():
                break
        painter.setPen(QColor(color))
        painter.drawText(box, flags, text)
