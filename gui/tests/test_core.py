import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from krk import firmware, flash, keycodes, settings


class V8(unittest.TestCase):
    source = (firmware.REPO / "keymaps/V8_keymap/keymap.c").read_text()

    def test_defaults_match_v8_keymap(self):
        def codes(text):
            body = re.search(r"LAYOUT\((.*?)\n    \)", text, re.S)[1]
            return re.sub(r"\s", "", body)

        self.assertEqual(codes(self.source), codes(firmware.keymap_c(settings.v8())))

    def test_defaults_match_v8_dial(self):
        self.assertRegex(self.source, r"if \(clockwise\) \{\s*tap_code\(KC_VOLD\)")
        self.assertIn("ENCODER_CCW_CW(KC_VOLU, KC_VOLD)", firmware.keymap_c(settings.v8()))

    def test_defaults_match_keyboard_config(self):
        text = (firmware.REPO / "config.h").read_text()
        ball = settings.v8()["ball"]
        self.assertIn(f"#define ROTATIONAL_TRANSFORM_ANGLE {ball['angle']}\n", text)
        for axis in "XY":
            enabled = bool(re.search(rf"^#define POINTING_DEVICE_INVERT_{axis}", text, re.M))
            self.assertEqual(enabled, ball[f"invert_{axis.lower()}"])


class Codes(unittest.TestCase):
    def test_mods_round_trip(self):
        mods, base = keycodes.split_mods("LCTL(LSFT(KC_Z))")
        self.assertEqual((mods, base), ({"LCTL", "LSFT"}, "KC_Z"))
        self.assertEqual(keycodes.join_mods(mods, base), "LCTL(LSFT(KC_Z))")

    def test_labels(self):
        self.assertEqual(keycodes.label("LGUI(KC_D)"), "Super+D")
        self.assertEqual(keycodes.label("MO(1)"), "Layer 2 while held")

    def test_problems(self):
        for bad in ("", "KC_A; }", "LCTL(KC_C", ")KC_A(", "MO(3)", "LT(3, KC_A)"):
            self.assertIsNotNone(keycodes.problem(bad, 2), bad)
        for good in ("KC_A", "LT(1, KC_A)", "LCTL(LSFT(KC_Z))"):
            self.assertIsNone(keycodes.problem(good, 2), good)


class Setup(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new" / "setup.json"
            self.assertEqual(settings.load(path), settings.v8())
            setup = settings.v8()
            setup["ball"]["scroll_percent"] = 150
            settings.save(path, setup)
            self.assertEqual(settings.load(path), setup)

    def test_out_of_range_is_refused(self):
        setup = settings.v8()
        setup["ball"]["pointer_cpi"] = 99999
        with self.assertRaises(ValueError):
            settings.check(setup)

    def test_removing_a_layer_fixes_references(self):
        setup = settings.v8()
        setup["layers"] += [settings.empty_layer(), settings.empty_layer()]
        keys = setup["layers"][0]["keys"]
        keys["0,1"], keys["0,2"], keys["0,3"] = "MO(1)", "TG(2)", "LT(2, KC_A)"
        settings.remove_layer(setup, 1)
        self.assertEqual([keys[k] for k in ("0,1", "0,2", "0,3")], ["KC_NO", "TG(1)", "LT(1, KC_A)"])
        settings.check(setup)


class Flash(unittest.TestCase):
    def run_write(self, info, drive_leaves=True, returns=True):
        with tempfile.TemporaryDirectory() as folder:
            mount = Path(folder) / "mount"
            mount.mkdir()
            if info:
                (mount / "INFO_UF2.TXT").write_text(info)
            uf2 = Path(folder) / "new.uf2"
            uf2.write_bytes(b"firmware")

            def drives():
                gone = drive_leaves and (mount / "new.uf2").exists()
                return [] if gone else [("/dev/fake", str(mount))]

            def wait(condition, seconds):
                return condition()

            with (
                mock.patch.object(flash, "find_drives", drives),
                mock.patch.object(flash, "keyboard_connected", lambda: returns),
                mock.patch.object(flash, "_wait", wait),
            ):
                try:
                    flash.write(uf2, "/dev/fake")
                finally:
                    copied = mount / "new.uf2"
                    self.copied = copied.read_bytes() if copied.exists() else None

    def test_success(self):
        self.run_write("Board-ID: RPI-RP2")
        self.assertEqual(self.copied, b"firmware")

    def test_other_drives_are_left_alone(self):
        for info in ("", "Board-ID: something else"):
            with self.assertRaises(flash.FlashError):
                self.run_write(info)
            self.assertIsNone(self.copied)

    def test_failures_are_reported(self):
        with self.assertRaisesRegex(flash.FlashError, "didn't accept"):
            self.run_write("RPI-RP2", drive_leaves=False)
        with self.assertRaisesRegex(flash.FlashError, "hasn't come back"):
            self.run_write("RPI-RP2", returns=False)


if __name__ == "__main__":
    unittest.main()
