# krkeyboard GUI

Sets what every button and the dial do, plus pointer, scroll and zoom speed.
Start it with `gui/krkeys`. The first start downloads QMK, the ARM compiler and
a Python venv into `gui/.deps` (about 2.6 GB); delete that folder to undo it.

Changes are saved as you make them, in `keymaps/krkeys/setup.json`. **Write to
keyboard** compiles the firmware and waits for the keyboard's write mode
(bootmagic): unplug it, hold the dial down, plug it back in. The write starts by
itself. If bootmagic ever fails, double-tapping the reset button on the
controller also starts write mode.

The other files in `keymaps/krkeys` are generated, so don't edit them by hand.
`keymaps/V8_keymap` is the starting point and is never changed.

| Shortcut | Does |
| --- | --- |
| Arrow keys | Move between buttons on the picture |
| Ctrl+F | Search functions |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo |
| Ctrl+Enter | Write to keyboard |
| Ctrl+Q | Quit |

Tests: `cd gui && .deps/venv/bin/python -m unittest discover tests`
