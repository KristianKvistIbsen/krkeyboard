"""The window."""

import json
import signal
import subprocess
import sys
import threading

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSlider, QSpinBox, QTabWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)  # fmt: skip

from . import board, firmware, flash, keycodes, settings, theme

CODE = Qt.ItemDataRole.UserRole


class CaptureButton(QPushButton):
    """Click it, press a key or shortcut, and it reports the QMK code."""

    captured = Signal(str)
    IDLE = "Press a key or shortcut to set it…"
    MODS = {"KC_LCTL": "LCTL", "KC_LSFT": "LSFT", "KC_LALT": "LALT", "KC_LGUI": "LGUI"}

    def __init__(self):
        super().__init__(self.IDLE)
        self.setCheckable(True)
        self.toggled.connect(self._toggled)
        self.held, self.last_mod = set(), None

    def _toggled(self, on):
        self.held, self.last_mod = set(), None
        self.setText("Press it now (click to cancel)" if on else self.IDLE)
        self.grabKeyboard() if on else self.releaseKeyboard()

    def hideEvent(self, event):
        self.setChecked(False)
        super().hideEvent(event)

    def event(self, event):
        # Tab and app shortcuts are answers here, not commands.
        if self.isChecked() and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if self.isChecked() and event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if not event.isAutoRepeat():
                code = keycodes.EVDEV.get(event.nativeScanCode() - 8)
                self.key(code, event.type() == QEvent.Type.KeyPress)
            return True
        return super().event(event)

    def key(self, code, pressed):
        if code is None:
            return
        modifier = code in keycodes.MOD_KEYS
        if pressed and modifier:
            self.held.add(code)
            self.last_mod = code
        elif pressed:
            self._finish(keycodes.join_mods({self.MODS.get(c, "") for c in self.held}, code))
        elif modifier and code == self.last_mod:
            self._finish(code)

    def _finish(self, code):
        self.setChecked(False)
        self.captured.emit(code)


class ButtonPanel(QWidget):
    """Chooses what the selected button does."""

    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.code, self.layer_count, self.on_dial = keycodes.NONE, 1, False
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17px; font-weight: 600")
        self.current = QLabel()
        self.capture = CaptureButton()
        self.capture.captured.connect(self.changed)

        mods = QHBoxLayout()
        mods.addWidget(QLabel("Together with"))
        self.mods = {}
        for name, text in keycodes.MODIFIERS:
            box = QCheckBox(text)
            box.clicked.connect(self._mods_clicked)
            self.mods[name] = box
            mods.addWidget(box)
        mods.addStretch()

        self.search = QLineEdit(placeholderText="Search functions", clearButtonEnabled=True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._pick_first)
        self.tree = QTreeWidget(headerHidden=True)
        self.tree.itemClicked.connect(self._item_chosen)
        self.tree.itemActivated.connect(self._item_chosen)

        self.raw = QLineEdit()
        self.raw.setToolTip("Any QMK code, such as LT(1, KC_SPC) or LSFT(KC_F10)")
        self.raw.editingFinished.connect(self._raw_done)
        raw = QHBoxLayout()
        raw.addWidget(QLabel("QMK code"))
        raw.addWidget(self.raw)
        self.error = QLabel(wordWrap=True)
        self.error.hide()

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        for item in (self.title, self.current, self.capture, mods, self.search, self.tree, raw):
            layout.addWidget(item) if isinstance(item, QWidget) else layout.addLayout(item)
        layout.addWidget(self.error)

    def show_button(self, name, code, layer_count):
        self.code = code
        on_dial = name in (board.DIAL_LEFT, board.DIAL_RIGHT)
        if not self.tree.topLevelItemCount() or (layer_count, on_dial) != (self.layer_count, self.on_dial):
            self.layer_count, self.on_dial = layer_count, on_dial
            self._fill()
        self.title.setText(board.describe(name))
        self.current.setText(f"Does: {keycodes.label(code)}")
        self.raw.setText(code)
        self.error.hide()
        mods, base = keycodes.split_mods(code)
        for mod, box in self.mods.items():
            box.setEnabled(keycodes.takes_mods(base))
            box.setChecked(mod in mods)
        self._mark()

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            for j in range(group.childCount()):
                yield group, group.child(j)

    def _fill(self):
        self.tree.clear()
        groups = dict(keycodes.CATALOG)
        groups["Layers"] = keycodes.layer_items(self.layer_count) if self.layer_count > 1 else []
        for title, items in groups.items():
            if self.on_dial:
                items = [i for i in items if i[0] not in keycodes.HOLD_ONLY and i[0][:3] != "MO("]
            if not items:
                continue
            group = QTreeWidgetItem(self.tree, [title])
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for code, text, words in items:
                item = QTreeWidgetItem(group, [text])
                item.setData(0, CODE, code)
                item.setData(0, CODE + 1, f"{title} {text} {words} {code}".lower())
        self._filter(self.search.text())

    def _mark(self):
        """Highlight the function in use, by itself or under its modifiers."""
        base = keycodes.split_mods(self.code)[1]
        found = {item.data(0, CODE): (group, item) for group, item in self._items()}
        group, item = found.get(self.code) or found.get(base) or (None, None)
        self.tree.collapseAll()
        self.tree.setCurrentItem(item)
        if item:
            group.setExpanded(True)
            self.tree.scrollToItem(item, QTreeWidget.ScrollHint.PositionAtCenter)

    def _filter(self, text):
        words = text.lower().split()
        for group, item in self._items():
            item.setHidden(not all(word in item.data(0, CODE + 1) for word in words))
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            group.setHidden(all(group.child(j).isHidden() for j in range(group.childCount())))
            group.setExpanded(bool(words))
        if not words:
            self._mark()

    def _pick_first(self):
        text = self.search.text().strip().lower()
        shown = [item for _, item in self._items() if not item.isHidden()]
        # "a" should give the letter A, not the first name with an a in it.
        exact = [item for item in shown if item.text(0).lower() == text]
        if text and shown:
            self._item_chosen((exact or shown)[0])

    def _item_chosen(self, item, _column=0):
        if code := item.data(0, CODE):
            self.changed.emit(code)
        else:
            item.setExpanded(not item.isExpanded())

    def _mods_clicked(self):
        mods = {name for name, box in self.mods.items() if box.isChecked()}
        self.changed.emit(keycodes.join_mods(mods, keycodes.split_mods(self.code)[1]))

    def _raw_done(self):
        code = self.raw.text().strip()
        if code == self.code:
            self.error.hide()
        elif why := keycodes.problem(code, self.layer_count):
            self.error.setText(why)
            self.error.show()
        else:
            self.changed.emit(code)


class BallPanel(QScrollArea):
    """Speeds, directions and how the ball buttons behave."""

    changed = Signal(str, object)
    SLIDERS = [
        ("pointer_cpi", "Pointer speed", " CPI", "How far the pointer moves for each turn of the ball."),
        ("slow_percent", "Slow pointer speed", " %", "Part of the normal pointer speed."),
        ("scroll_percent", "Scroll speed", " %", "100 % is the speed in your V8 keymap."),
        ("zoom_percent", "Zoom speed", " %", "100 % is the speed in your V8 keymap."),
        ("angle", "Ball rotation", "°", "Turn this until rolling straight up moves the pointer straight up."),
    ]
    CHECKS = [
        ("scroll_toggle", "Scroll button switches on and off (instead of holding it)"),
        ("zoom_toggle", "Zoom button switches on and off (instead of holding it)"),
        ("slow_toggle", "Slow button switches on and off (instead of holding it)"),
        ("reverse_scroll_v", "Reverse up/down scrolling"),
        ("reverse_scroll_h", "Reverse left/right scrolling"),
        ("invert_x", "Mirror the ball left/right"),
        ("invert_y", "Mirror the ball up/down"),
    ]

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        self.numbers, self.checks = {}, {}
        for name, text, suffix, help_text in self.SLIDERS:
            _, low, high, step = settings.NUMBERS[name]
            title = QLabel(text)
            title.setStyleSheet("font-weight: 600")
            slider = QSlider(Qt.Orientation.Horizontal)
            # The slider counts steps, so it can only stop on allowed values.
            slider.setRange(low // step, high // step)
            slider.setAccessibleName(text)
            box = QSpinBox(minimum=low, maximum=high, singleStep=step, suffix=suffix)
            box.setKeyboardTracking(False)
            box.setMinimumWidth(110)
            box.setAccessibleName(text)
            slider.valueChanged.connect(lambda value, box=box, step=step: box.setValue(value * step))
            box.valueChanged.connect(lambda value, name=name: self._number(name, value))
            row = QHBoxLayout()
            row.addWidget(slider)
            row.addWidget(box)
            note = QLabel(help_text, wordWrap=True)
            note.setForegroundRole(note.palette().ColorRole.PlaceholderText)
            layout.addWidget(title)
            layout.addLayout(row)
            layout.addWidget(note)
            layout.addSpacing(8)
            self.numbers[name] = (slider, box, step)
        for name, text in self.CHECKS:
            box = QCheckBox(text)
            box.clicked.connect(lambda on, name=name: self.changed.emit(name, on))
            layout.addWidget(box)
            self.checks[name] = box
        layout.addStretch()
        self.setWidget(inner)

    def _number(self, name, value):
        slider, box, step = self.numbers[name]
        value = round(value / step) * step
        with QSignalBlocker(slider), QSignalBlocker(box):
            slider.setValue(value // step)
            box.setValue(value)
        self.changed.emit(name, value)

    def show_ball(self, ball):
        for name, (slider, box, step) in self.numbers.items():
            with QSignalBlocker(slider), QSignalBlocker(box):
                slider.setValue(ball[name] // step)
                box.setValue(ball[name])
        for name, box in self.checks.items():
            box.setChecked(ball[name])


class Work(QObject):
    """Runs slow jobs on a thread; results come back as signals."""

    built = Signal(object)
    written = Signal(object)

    def start(self, job, done):
        def run():
            try:
                job()
                error = None
            except Exception as caught:  # Every failure is shown in the dialog.
                error = caught
            done.emit(error)

        # Not a daemon: closing the window must not cut a write short.
        threading.Thread(target=run).start()


class WriteDialog(QDialog):
    """Compiles, waits for write mode, writes."""

    written = Signal()

    def __init__(self, setup, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Write to keyboard")
        self.setMinimumWidth(520)
        self.setup, self.busy = setup, False
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17px; font-weight: 600")
        self.text = QLabel(wordWrap=True)
        self.bar = QProgressBar(maximum=0, textVisible=False)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMinimumHeight(220)
        self.button = QPushButton("Cancel")
        self.button.clicked.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        for widget in (self.title, self.text, self.bar, self.log, self.button):
            layout.addWidget(widget)

        self.work = Work(self)
        self.work.built.connect(self._built)
        self.work.written.connect(self._written)
        self.timer = QTimer(self, interval=700)
        self.timer.timeout.connect(self._look)

    def start(self):
        self._say("Building the firmware…", "This takes a few seconds.", busy=True)
        self.work.start(lambda: firmware.build(self.setup), self.work.built)

    def _say(self, title, text, busy, log=""):
        self.title.setText(title)
        self.text.setText(text)
        self.bar.setVisible(busy)
        self.log.setPlainText(log)
        self.log.setVisible(bool(log))
        self.adjustSize()

    def _failed(self, title, error):
        log = getattr(error, "log", "")
        self._say(title, str(error), busy=False, log=log)
        self.button.setText("Close")

    def _built(self, error):
        if not self.isVisible():
            return
        if error:
            return self._failed("The firmware didn't build", error)
        self._say(
            "Put the keyboard in write mode",
            "1. Unplug the keyboard's USB cable.\n"
            "2. Press the dial down and hold it.\n"
            "3. Plug the cable back in, then let go.\n\n"
            "Writing starts by itself when the keyboard shows up.",
            busy=True,
        )
        self.timer.start()

    def _look(self):
        try:
            drives = flash.find_drives()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.timer.stop()
            return self._failed("Couldn't look for the keyboard", error)
        if len(drives) > 1:
            self.text.setText("More than one RP2040 is in write mode. Unplug the others.")
        elif drives:
            self.timer.stop()
            self.busy = True
            self.button.setEnabled(False)
            self._say("Writing…", "Leave the keyboard plugged in.", busy=True)
            device = drives[0][0]
            self.work.start(lambda: flash.write(firmware.UF2, device), self.work.written)

    def _written(self, error):
        self.busy = False
        self.button.setEnabled(True)
        if error:
            return self._failed("The keyboard wasn't updated", error)
        settings.write_atomic(firmware.WRITTEN_FILE, json.dumps(self.setup))
        self._say("Done", "The keyboard has restarted with your new setup.", busy=False)
        self.button.setText("Close")
        self.written.emit()

    def reject(self):
        if not self.busy:
            self.timer.stop()
            super().reject()


class Window(QMainWindow):
    def __init__(self, path=firmware.SETUP_FILE, marker="#ff9f1c"):
        super().__init__()
        self.path = path
        self.setWindowTitle("krkeyboard")
        self.resize(1120, 720)
        self.layer, self.selected, self.last_button = 0, "4,3", "4,3"
        self.undo_steps, self.redo_steps = [], []
        self.last_change = None
        problem = None
        try:
            self.setup = settings.load(path)
        except (OSError, ValueError) as error:
            problem, self.setup = error, settings.v8()

        self.board = board.Board(marker)
        self.board.picked.connect(self.pick)
        self.layer_row = QHBoxLayout()
        self.layer_group = QButtonGroup(self)
        self.layer_group.idClicked.connect(self.show_layer)
        self.hint = QLabel(wordWrap=True)

        self.button_panel, self.ball_panel = ButtonPanel(), BallPanel()
        self.button_panel.changed.connect(self.set_function)
        self.ball_panel.changed.connect(self.set_ball)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.button_panel, "Button")
        self.tabs.addTab(self.ball_panel, "Ball")
        self.tabs.setFixedWidth(410)
        self.tabs.currentChanged.connect(self._tab_changed)

        self.status = QLabel()
        self.undo_button = QPushButton("Undo", clicked=self.undo)
        reset = QPushButton("Reset to V8", clicked=self.reset)
        self.write_button = QPushButton("Write to keyboard…", clicked=self.write)
        self.write_button.setDefault(True)
        self.write_button.setStyleSheet(
            "QPushButton { background: palette(highlight); color: palette(highlighted-text);"
            " padding: 7px 16px; font-weight: 600; border: none; border-radius: 4px }"
            "QPushButton:focus { border: 2px solid palette(text) }"
        )

        left = QVBoxLayout()
        left.addLayout(self.layer_row)
        left.addWidget(self.board, 1)
        left.addWidget(self.hint)
        top = QHBoxLayout()
        top.addLayout(left, 1)
        top.addWidget(self.tabs)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        for button in (self.undo_button, reset, self.write_button):
            bottom.addWidget(button)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        layout.addLayout(top, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(root)

        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        QShortcut(QKeySequence("Ctrl+Return"), self, self.write)
        QShortcut(QKeySequence("Ctrl+F"), self, self.find)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)
        self.refresh()
        self.board.setFocus()
        if problem:
            # Keep the unreadable file: the next change would replace it.
            backup = path.with_suffix(".broken.json")
            path.replace(backup)
            QTimer.singleShot(0, lambda: QMessageBox.warning(
                self, "Settings not read",
                f"{problem}\n\nStarted from V8 instead. The old file is kept as {backup.name}.",
            ))  # fmt: skip

    # Changing things

    def change(self, edit, merge=None):
        """Apply an edit, save it, and remember how to undo it."""
        before = settings.clone(self.setup)
        edit(self.setup)
        if self.setup == before:
            return self.refresh()
        try:
            settings.save(self.path, self.setup)
        except (OSError, ValueError) as error:
            self.setup = before
            self.refresh()
            QMessageBox.warning(self, "Not saved", str(error))
            return
        # One drag of a slider is one undo step.
        if merge is None or merge != self.last_change:
            self.undo_steps.append(before)
        self.last_change = merge
        self.redo_steps.clear()
        self.refresh()

    def _step(self, source, target):
        if source:
            target.append(self.setup)
            self.setup = source.pop()
            self.last_change = None
            settings.save(self.path, self.setup)
            self.refresh()

    def undo(self):
        self._step(self.undo_steps, self.redo_steps)

    def redo(self):
        self._step(self.redo_steps, self.undo_steps)

    def set_function(self, code):
        layer, name = self.layer, self.selected
        self.change(lambda setup: board.set_code(setup["layers"][layer], name, code))

    def set_ball(self, name, value):
        self.change(lambda setup: setup["ball"].update({name: value}), merge=name)

    def add_layer(self):
        self.layer = len(self.setup["layers"])
        self.change(lambda setup: setup["layers"].append(settings.empty_layer()))

    def delete_layer(self):
        self.change(lambda setup: settings.remove_layer(setup, self.layer))

    def reset(self):
        question = "Set every button, layer and speed back to your V8 keymap? You can undo this."
        if QMessageBox.question(self, "Reset to V8", question) == QMessageBox.StandardButton.Yes:
            self.change(lambda setup: (setup.clear(), setup.update(settings.v8())))

    # Showing things

    def pick(self, name):
        if name == board.BALL_ID:
            self.tabs.setCurrentWidget(self.ball_panel)
        else:
            self.last_button = name
            self.tabs.setCurrentWidget(self.button_panel)
        self.selected = name
        self.last_change = None
        self.refresh()

    def _tab_changed(self, index):
        name = self.last_button if index == 0 else board.BALL_ID
        if name != self.selected:
            self.pick(name)

    def show_layer(self, index):
        self.layer = index
        self.refresh()

    def find(self):
        if self.selected == board.BALL_ID:
            self.pick(self.last_button)
        self.button_panel.search.setFocus()
        self.button_panel.search.selectAll()

    def refresh(self):
        layers = self.setup["layers"]
        self.layer = min(self.layer, len(layers) - 1)
        self._refresh_layers(len(layers))
        self.board.show_setup(self.setup, self.layer, self.selected)
        if self.selected != board.BALL_ID:
            code = board.get_code(layers[self.layer], self.selected)
            self.button_panel.show_button(self.selected, code, len(layers))
        self.ball_panel.show_ball(self.setup["ball"])
        self.undo_button.setEnabled(bool(self.undo_steps))

        codes = [c for la in layers for c in [*la["keys"].values(), *la["dial"].values()]]
        reached = {int(m[2] or m[3]) for c in codes for m in keycodes.LAYER_CODE.finditer(c)}
        lost = self.layer > 0 and self.layer not in reached
        self.hint.setText(
            f"No button leads to layer {self.layer + 1} yet. Pick a button on another layer "
            f"and give it a function from Layers." if lost else ""
        )  # fmt: skip
        self.hint.setVisible(lost)

        try:
            written = json.loads(firmware.WRITTEN_FILE.read_text())
        except (OSError, ValueError):
            written = None
        if written == self.setup:
            self.status.setText("The keyboard has this setup.")
        elif written:
            self.status.setText("Saved here. Changes not on the keyboard yet.")
        else:
            self.status.setText("Not written to the keyboard from here yet.")

    def _refresh_layers(self, count):
        while item := self.layer_row.takeAt(0):
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
        for index in range(count):
            button = QPushButton(f"Layer {index + 1}", checkable=True, checked=index == self.layer)
            button.setStyleSheet(
                "QPushButton:checked { background: palette(highlight);"
                " color: palette(highlighted-text); font-weight: 600 }"
            )
            self.layer_group.addButton(button, index)
            self.layer_row.addWidget(button)
        add = QPushButton("+ Add layer", clicked=self.add_layer, enabled=count < settings.MAX_LAYERS)
        self.layer_row.addWidget(add)
        self.layer_row.addStretch()
        if self.layer > 0:
            self.layer_row.addWidget(QPushButton("Delete layer", clicked=self.delete_layer))

    def write(self):
        dialog = WriteDialog(settings.clone(self.setup), self)
        dialog.written.connect(self.refresh)
        QTimer.singleShot(0, dialog.start)
        dialog.exec()


def desktop_is_danish():
    try:
        result = subprocess.run(
            ["hyprctl", "getoption", "input:kb_layout"], capture_output=True, text=True, timeout=2
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.stdout.startswith("str: dk")


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(sys.argv)
    app.setApplicationName("krkeyboard")
    app.setDesktopFileName("krkeys")
    app.setStyle("Fusion")
    colors = theme.load()
    app.setPalette(theme.palette(colors))
    if desktop_is_danish():
        keycodes.use_danish_labels()
    window = Window(marker=colors["marker"])
    window.show()
    return app.exec()
