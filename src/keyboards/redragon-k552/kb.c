#include <stdint.h>
#include <stdbool.h>
#include "keycodes.h"
#include "kbdef.h"
#include "keyboard.h"
#include "debug.h"
#include "report.h"
#include "usb.h"
#include "app.h"
#include "matrix.h"
#include "settings.h"

#ifdef RF_ENABLED
#    include "rf_controller.h"
#endif

typedef enum {
    KEYBOARD_CONN_MODE_RF  = 0,
    KEYBOARD_CONN_MODE_USB = 1,
} user_keyboard_conn_mode_t;

typedef enum {
    KEYBOARD_OS_MODE_WIN = 0,
    KEYBOARD_OS_MODE_MAC = 1,
} user_keyboard_os_mode_t;

typedef struct {
    user_keyboard_conn_mode_t conn_mode;
    user_keyboard_os_mode_t   os_mode;
} user_keyboard_state_t;

volatile __xdata user_keyboard_state_t user_keyboard_state;

// Windows key locked (Fn+Windows); unlocked again after a power cycle.
static __xdata bool win_locked;
static __xdata bool boot_check_done;

// While UL_MODE (the "?" key on the Fn layer) is held, the RGB_* chords adjust the
// underglow instead of the main backlight. Held in xdata to spare internal RAM.
static __xdata bool ul_mode_active;

// While RESET_HOLD (Fn+Tab) is held, pressing FACT_RESET (V) factory-resets settings.
static __xdata bool reset_mode_active;

void kb_init()
{
    user_keyboard_state.conn_mode = CONN_MODE_SWITCH;
    user_keyboard_state.os_mode   = OS_MODE_SWITCH;
    win_locked                    = false;
    boot_check_done               = false;
    ul_mode_active                = false;
    reset_mode_active             = false;
    app_init();
}

bool kb_win_locked(void)
{
    return win_locked;
}

void kb_update_switches()
{
    if (user_keyboard_state.conn_mode != CONN_MODE_SWITCH) {
        app_macro_stop(); // its keys are released where they were pressed
        user_keyboard_state.conn_mode = CONN_MODE_SWITCH;
        switch (user_keyboard_state.conn_mode) {
            case KEYBOARD_CONN_MODE_USB:
                dprintf("USB_MODE\r\n");
                break;
            case KEYBOARD_CONN_MODE_RF:
                dprintf("RF_MODE\r\n");
                break;
        }
    }

    if (user_keyboard_state.os_mode != OS_MODE_SWITCH) {
        user_keyboard_state.os_mode = OS_MODE_SWITCH;
        switch (user_keyboard_state.os_mode) {
            case KEYBOARD_OS_MODE_MAC:
                dprintf("MAC_MODE\r\n");
                break;
            case KEYBOARD_OS_MODE_WIN:
                dprintf("WIN_MODE\r\n");
                break;
        }
    }
}

#ifdef RF_ENABLED
static rf_mode_t kb_keycode_to_rf_mode(uint16_t keycode)
{
    switch (keycode) {
        case LNK_BT1:
            return RF_MODE_BT1;
        case LNK_BT2:
            return RF_MODE_BT2;
        case LNK_BT3:
            return RF_MODE_BT3;
        case LNK_24G:
        default:
            return RF_MODE_2_4G;
    }
}
#endif

extern void indicators_next_effect();
extern void indicators_prev_effect();
extern void indicators_brightness_up();
extern void indicators_brightness_down();
extern void indicators_speed_up();
extern void indicators_speed_down();
extern void indicators_ul_next_effect();
extern void indicators_ul_prev_effect();
extern void indicators_ul_brightness_up();
extern void indicators_ul_brightness_down();
extern void indicators_ul_speed_up();
extern void indicators_ul_speed_down();
extern void indicators_factory_reset();
extern void indicators_toggle();

bool kb_process_record(uint16_t keycode, bool key_pressed)
{
    if (keycode >= APP_MACRO_0 && keycode <= APP_MACRO_LAST) {
        app_macro_key((uint8_t)(keycode - APP_MACRO_0), key_pressed);
        return false;
    }

    switch (keycode) {
        case KC_LEFT_GUI:
        case KC_RIGHT_GUI:
            return !(win_locked && key_pressed); // releasing always passes
        case KB_WIN_LOCK:
            if (key_pressed) {
                win_locked = !win_locked;
            }
            return false;
        case KB_RESTART:
            if (key_pressed) {
                app_restart();
            }
            return false;
        case KB_LED_TOG:
            if (key_pressed) {
                indicators_toggle();
            }
            return false;
        case UL_MODE:
            ul_mode_active = key_pressed;
            return false;
        case RESET_HOLD:
            reset_mode_active = key_pressed;
            return false;
        case FACT_RESET:
            if (key_pressed && reset_mode_active) {
                indicators_factory_reset();
            }
            return false;
        case RGB_FX_NEXT:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_next_effect();
                } else {
                    indicators_next_effect();
                }
            }
            return false;
        case RGB_FX_PREV:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_prev_effect();
                } else {
                    indicators_prev_effect();
                }
            }
            return false;
        case RGB_BRI_UP:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_brightness_up();
                } else {
                    indicators_brightness_up();
                }
            }
            return false;
        case RGB_BRI_DN:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_brightness_down();
                } else {
                    indicators_brightness_down();
                }
            }
            return false;
        case RGB_SPD_UP:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_speed_up();
                } else {
                    indicators_speed_up();
                }
            }
            return false;
        case RGB_SPD_DN:
            if (key_pressed) {
                if (ul_mode_active) {
                    indicators_ul_speed_down();
                } else {
                    indicators_speed_down();
                }
            }
            return false;
#ifdef RF_ENABLED
        case LNK_BT1:
        case LNK_BT2:
        case LNK_BT3:
        case LNK_24G:
            if (user_keyboard_state.conn_mode == KEYBOARD_CONN_MODE_RF) {
                rf_set_link(kb_keycode_to_rf_mode(keycode));
            }
            return false;
#endif
        default:
            return true;
    }
}

void kb_send_report(__xdata report_keyboard_t *report)
{
    switch (user_keyboard_state.conn_mode) {
        case KEYBOARD_CONN_MODE_USB:
            usb_send_report(report);
            break;
#ifdef RF_ENABLED
        case KEYBOARD_CONN_MODE_RF:
            rf_send_report(report);
            break;
#endif
    }
}

void kb_send_nkro(__xdata report_nkro_t *report)
{
    switch (user_keyboard_state.conn_mode) {
        case KEYBOARD_CONN_MODE_USB:
            usb_send_nkro(report);
            break;
#ifdef RF_ENABLED
        case KEYBOARD_CONN_MODE_RF:
            rf_send_nkro(report);
            break;
#endif
    }
}

void kb_send_extra(__xdata report_extra_t *report)
{
    switch (user_keyboard_state.conn_mode) {
        case KEYBOARD_CONN_MODE_USB:
            usb_send_extra(report);
            break;
#ifdef RF_ENABLED
        case KEYBOARD_CONN_MODE_RF:
            rf_send_extra(report);
            break;
#endif
    }
}

uint16_t ticks = 0;

void kb_update()
{
#ifdef RF_ENABLED
    if (user_keyboard_state.conn_mode == KEYBOARD_CONN_MODE_RF) {
        if (ticks > 20000) {
            EA = 0;
            rf_update_keyboard_state(&keyboard_state);
            ticks = 0;
            EA    = 1;
        }
    }
#endif
    ticks++;

    // Holding Backspace while plugging in the cable restores the defaults. It reads the
    // physical position, so it works even if the keymap was changed by mistake. Waits for
    // about 40 scans (~0.2 s) so the key filter already has a result.
    if (!boot_check_done && matrix_scan_count() >= 40) {
        boot_check_done = true;
        if (matrix_get_col(BOOT_RESET_COL) & (1 << BOOT_RESET_ROW)) {
            app_factory_reset();
        }
    }

    app_task();
    settings_task(matrix_scan_count());
}
