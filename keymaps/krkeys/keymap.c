// Made by the GUI in gui/. Change it there: this file is overwritten.
#include QMK_KEYBOARD_H

enum custom_keycodes {
    MS_SCRL = SAFE_RANGE,  // Ball scrolls
    MS_ZOOM,               // Ball zooms (Ctrl + scroll)
    MS_SLOW,               // Ball moves the pointer slowly
};

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [0] = LAYOUT(
        KC_WWW_BACK, KC_WWW_FORWARD, KC_F5, KC_HOME, KC_END,
        MS_BTN1, MS_BTN2, MS_BTN3, LGUI(KC_D), LGUI(KC_TAB),
        KC_MPLY, MS_ZOOM, MS_SCRL, KC_BSPC, KC_UP, KC_RGHT,
        KC_LEFT, KC_DOWN,
        LALT(KC_TAB), LCTL(KC_V), LCTL(KC_C), KC_ENT, KC_DEL, MS_SLOW
    )
};

// The dial is wired so that turning it right counts as counter-clockwise.
const uint16_t PROGMEM encoder_map[][NUM_ENCODERS][NUM_DIRECTIONS] = {
    [0] = { ENCODER_CCW_CW(KC_VOLU, KC_VOLD) }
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
            update_mode(&scroll_mode, pressed, false);
            return false;
        case MS_ZOOM: {
            const bool before = zoom_mode;
            update_mode(&zoom_mode, pressed, false);
            if (zoom_mode && !before) {
                register_code(KC_LCTL);
            } else if (!zoom_mode && before) {
                unregister_code(KC_LCTL);
            }
            return false;
        }
        case MS_SLOW:
            update_mode(&slow_mode, pressed, true);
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
        const int32_t speed = zoom_mode ? 100 : 100;

        mouse_report.v = -take_steps(&scroll_v, mouse_report.y * speed, SCROLL_DIVISOR);
        mouse_report.h = take_steps(&scroll_h, mouse_report.x * speed, SCROLL_DIVISOR);
        mouse_report.x = 0;
        mouse_report.y = 0;
    } else if (slow_mode) {
        mouse_report.x = take_steps(&slow_x, mouse_report.x * 5, 100);
        mouse_report.y = take_steps(&slow_y, mouse_report.y * 5, 100);
    } else {
        scroll_v = scroll_h = slow_x = slow_y = 0;
    }

    return mouse_report;
}
