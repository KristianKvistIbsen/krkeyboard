import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from krk import app, board, firmware, settings

qt = QApplication.instance() or QApplication([])


class WindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "setup.json"
        written = mock.patch.object(firmware, "WRITTEN_FILE", Path(folder.name) / "written.json")
        written.start()
        self.addCleanup(written.stop)
        self.window = app.Window(self.path)
        self.window.show()
        self.addCleanup(self.window.close)

    def click(self, name):
        QTest.mouseClick(self.window.board, Qt.MouseButton.LeftButton, pos=self.window.board.center_of(name))

    def code(self, name, layer=0):
        """What the saved file says, not just what the window holds."""
        return board.get_code(settings.load(self.path)["layers"][layer], name)

    def press(self, *events):
        """Send (Linux key number, pressed) to the capture button."""
        for number, down in events:
            kind = QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease
            event = QKeyEvent(kind, 0, Qt.KeyboardModifier.NoModifier, number + 8, 0, 0)
            qt.sendEvent(self.window.button_panel.capture, event)

    def test_every_part_can_be_clicked_and_changed(self):
        for name in [*settings.KEYS, board.DIAL_LEFT, board.DIAL_RIGHT]:
            self.click(name)
            self.assertEqual(self.window.selected, name)
            self.window.button_panel.search.setText("KC_F13")
            QTest.keyClick(self.window.button_panel.search, Qt.Key.Key_Return)
            self.assertEqual(self.code(name), "KC_F13")

    def test_exact_search_wins(self):
        self.window.button_panel.search.setText("a")
        QTest.keyClick(self.window.button_panel.search, Qt.Key.Key_Return)
        self.assertEqual(self.code("4,3"), "KC_A")

    def test_modifiers_and_undo(self):
        self.click("4,3")
        self.window.button_panel.mods["LCTL"].click()
        self.window.button_panel.mods["LSFT"].click()
        self.assertEqual(self.code("4,3"), "LCTL(LSFT(KC_ENT))")
        self.window.undo()
        self.assertEqual(self.code("4,3"), "LCTL(KC_ENT)")
        self.window.redo()
        self.assertEqual(self.code("4,3"), "LCTL(LSFT(KC_ENT))")

    def test_capture_shortcut(self):
        self.window.button_panel.capture.click()
        self.press((29, True), (42, True), (20, True))
        self.assertEqual(self.code("4,3"), "LCTL(LSFT(KC_T))")

    def test_capture_modifier_alone(self):
        self.window.button_panel.capture.click()
        self.press((56, True), (56, False))
        self.assertEqual(self.code("4,3"), "KC_LALT")

    def test_bad_raw_code_is_refused(self):
        raw = self.window.button_panel.raw
        raw.setText("LCTL(KC_A")
        raw.editingFinished.emit()
        self.assertTrue(self.window.button_panel.error.isVisible())
        self.assertFalse(self.path.exists())
        raw.setText("LSFT(KC_F10)")
        raw.editingFinished.emit()
        self.assertEqual(self.code("4,3"), "LSFT(KC_F10)")

    def test_ball_settings(self):
        self.click(board.BALL_ID)
        self.assertIs(self.window.tabs.currentWidget(), self.window.ball_panel)
        slider = self.window.ball_panel.numbers["scroll_percent"][0]
        slider.setValue(30)
        slider.setValue(32)
        self.window.ball_panel.checks["scroll_toggle"].click()
        ball = settings.load(self.path)["ball"]
        self.assertEqual((ball["scroll_percent"], ball["scroll_toggle"]), (160, True))
        self.window.undo()
        self.window.undo()  # Both slider moves are one step.
        self.assertEqual(settings.load(self.path), settings.v8())

    def test_ball_tab_and_button_tab_follow_the_selection(self):
        self.click("0,3")
        self.window.tabs.setCurrentIndex(1)
        self.assertEqual(self.window.selected, board.BALL_ID)
        self.window.tabs.setCurrentIndex(0)
        self.assertEqual(self.window.selected, "0,3")

    def test_layers(self):
        self.window.add_layer()
        self.assertTrue(self.window.hint.isVisible())
        self.window.set_function("KC_1")
        self.window.show_layer(0)
        self.click("4,5")
        self.window.set_function("MO(1)")
        self.window.show_layer(1)
        self.assertFalse(self.window.hint.isVisible())
        self.window.delete_layer()
        self.assertEqual(self.code("4,5"), "KC_NO")

    def test_reset(self):
        self.window.set_function("KC_A")
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.window.reset()
        self.assertEqual(settings.load(self.path), settings.v8())

    def test_broken_settings_are_kept(self):
        self.path.write_text("{broken")
        with mock.patch.object(QMessageBox, "warning"):
            window = app.Window(self.path)
            qt.processEvents()
        self.assertEqual(window.setup, settings.v8())
        self.assertEqual(self.path.with_suffix(".broken.json").read_text(), "{broken")

    def run_dialog(self, build=None, write=None):
        dialog = app.WriteDialog(self.window.setup, self.window)
        dialog.written.connect(self.window.refresh)
        dialog.show()
        with (
            mock.patch.object(firmware, "build", build or mock.Mock()),
            mock.patch.object(app.flash, "write", write or mock.Mock()),
            mock.patch.object(app.flash, "find_drives", return_value=[("/dev/fake", None)]),
        ):
            dialog.start()
            deadline = time.monotonic() + 5
            while dialog.button.text() != "Close" and time.monotonic() < deadline:
                QTest.qWait(20)
            self.assertEqual(dialog.button.text(), "Close")
        dialog.reject()
        return dialog

    def test_write(self):
        write = mock.Mock()
        dialog = self.run_dialog(write=write)
        self.assertEqual(dialog.title.text(), "Done")
        write.assert_called_once_with(firmware.UF2, "/dev/fake")
        self.assertEqual(self.window.status.text(), "The keyboard has this setup.")
        self.window.set_function("KC_A")
        self.assertIn("not on the keyboard", self.window.status.text())

    def test_failures_are_shown_and_nothing_is_marked_written(self):
        error = firmware.BuildError("QMK doesn't know the code KC_OOPS.", "long log")
        write = mock.Mock()
        dialog = self.run_dialog(build=mock.Mock(side_effect=error), write=write)
        self.assertIn("KC_OOPS", dialog.text.text())
        write.assert_not_called()
        dialog = self.run_dialog(write=mock.Mock(side_effect=app.flash.FlashError("no")))
        self.assertIn("wasn't updated", dialog.title.text())
        self.assertFalse(firmware.WRITTEN_FILE.exists())


if __name__ == "__main__":
    unittest.main()
