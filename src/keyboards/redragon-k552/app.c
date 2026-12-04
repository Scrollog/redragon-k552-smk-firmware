#include "app.h"
#include "layout.h"
#include "matrix.h"
#include "flash.h"
#include "host.h"
#include "report.h"
#include "settings.h"
#include "usb.h"
#include "watchdog.h"
#include "kb.h"
#include "sh68f90a.h"
#include <stdbool.h>
#include <string.h>

// Everything here runs in the main loop. The variables live in __xdata because internal
// RAM is almost full. The USB interrupt only touches app_rx
// (while app_rx_pending == 0) and app_rx_pending.

__xdata uint16_t app_keymap[APP_LAYERS][MATRIX_ROWS][MATRIX_COLS];
__xdata uint8_t  app_colors[APP_COLORS_SIZE];
static __xdata uint8_t app_macros[APP_MACRO_SIZE];

__xdata uint8_t          app_rx[APP_REPORT_SIZE];
volatile __xdata uint8_t app_rx_pending;
static __xdata uint8_t   app_tx[APP_REPORT_SIZE];

static __xdata uint8_t app_number[APP_NUMBER_SIZE]; // all zeros = none

extern void settings_defaults(void);
extern void settings_clamp(void);
extern void indicators_blank(void);
extern volatile __xdata uint8_t host_rgb_active;

static __xdata uint16_t region_size;
static __xdata uint8_t *__xdata region_ptr;

// The keymap has two flash records (layers 0-1 and 2-3), because one holds 506 bytes at
// most. The other regions have one.
#define KEYMAP_RECORD_SIZE (APP_KEYMAP_SIZE / 2)
#define REGION_PARTS(region) ((region) == APP_REGION_KEYMAP ? 2 : 1)
_Static_assert(KEYMAP_RECORD_SIZE <= 506, "keymap record too big for a flash sector");

// --------------------------------------------------------------- regions

static bool region_select(uint8_t region)
{
    switch (region) {
        case APP_REGION_SETTINGS:
            region_ptr  = (__xdata uint8_t *)&user_settings;
            region_size = sizeof(user_settings);
            return true;
        case APP_REGION_KEYMAP:
            region_ptr  = (__xdata uint8_t *)app_keymap;
            region_size = APP_KEYMAP_SIZE;
            return true;
        case APP_REGION_COLORS:
            region_ptr  = app_colors;
            region_size = APP_COLORS_SIZE;
            return true;
        case APP_REGION_MACROS:
            region_ptr  = app_macros;
            region_size = APP_MACRO_SIZE;
            return true;
        default:
            return false;
    }
}

// Which flash records are valid (bit RECORD_BIT): checked when loading, so STATUS does not
// need to add them up again.
#define RECORD_BIT(region, part) (uint8_t)(1 << ((part) ? APP_REGION_COUNT : (region)))
static __xdata uint8_t records_valid;

// Factory value of one byte of a region (the settings have their own code).
static uint8_t region_default(uint8_t region, uint16_t offset)
{
    switch (region) {
        case APP_REGION_KEYMAP:
            return ((const __code uint8_t *)keymaps)[offset];
        case APP_REGION_COLORS:
            return 255;
        default:
            return 0;
    }
}

static void region_defaults(uint8_t region)
{
    __xdata uint16_t n;

    if (region == APP_REGION_SETTINGS) {
        settings_defaults();
        settings_mark_saved();
        return;
    }
    region_select(region);
    for (n = 0; n < region_size; n++) {
        region_ptr[n] = region_default(region, n);
    }
}

// Points the flash_* arguments to one record of the region.
static void region_flash(uint8_t region, uint8_t part)
{
    region_select(region);
    flash_ptr = region_ptr;
    flash_len = region_size;
    switch (region) {
        case APP_REGION_SETTINGS:
            flash_addr = FLASH_ADDR_SETTINGS;
            break;
        case APP_REGION_KEYMAP:
            flash_len = KEYMAP_RECORD_SIZE;
            if (part) {
                flash_addr = FLASH_ADDR_KEYMAP2;
                flash_ptr += KEYMAP_RECORD_SIZE;
            } else {
                flash_addr = FLASH_ADDR_KEYMAP;
            }
            break;
        case APP_REGION_COLORS:
            flash_addr = FLASH_ADDR_COLORS;
            break;
        default:
            flash_addr = FLASH_ADDR_MACROS;
            break;
    }
}

static void region_load(uint8_t region)
{
    __xdata uint8_t part;

    for (part = 0; part < REGION_PARTS(region); part++) {
        region_flash(region, part);
        if (flash_record_load()) {
            records_valid |= RECORD_BIT(region, part);
        }
    }
}

static void region_save(uint8_t region)
{
    __xdata uint8_t part;

    if (region == APP_REGION_SETTINGS) {
        settings_save();
        return;
    }
    for (part = 0; part < REGION_PARTS(region); part++) {
        region_flash(region, part);
        flash_record_save();
        records_valid |= RECORD_BIT(region, part);
#ifdef WATCHDOG_ENABLE
        CLR_WDT();
#endif
    }
}

static void region_reset(uint8_t region)
{
    __xdata uint8_t part;

    region_defaults(region);
    for (part = 0; part < REGION_PARTS(region); part++) {
        region_flash(region, part);
        flash_record_erase();
        records_valid &= ~RECORD_BIT(region, part);
    }
}

static void number_flash(void)
{
    flash_addr = FLASH_ADDR_NUMBER;
    flash_ptr  = app_number;
    flash_len  = APP_NUMBER_SIZE;
}

// ---------------------------------------------------------------- macros

#define MACRO_HELD_MAX 8
#define MACRO_STEP_TICKS 3 // ~13 ms between steps: the PC must see every report

static __xdata bool     macro_playing;
static __xdata uint16_t macro_pos;
static __xdata uint16_t macro_wait; // in scan ticks
static __xdata uint8_t  macro_tap;  // key of a TAP waiting to be released
static __xdata bool     macro_media; // media key waiting to be released
static __xdata uint8_t  macro_mode;
static __xdata uint8_t  macro_index;
static __xdata uint16_t macro_first; // first step after the mode
static __xdata uint8_t  macro_usb;   // usb_reset_count already seen
static __xdata uint8_t  macro_held[MACRO_HELD_MAX];
static __xdata uint8_t  last_tick;

static void macro_key_down(uint8_t key)
{
    __xdata uint8_t i;

    for (i = 0; i < MACRO_HELD_MAX; i++) {
        if (macro_held[i] == 0 || macro_held[i] == key) {
            macro_held[i] = key;
            break;
        }
    }
    if (i == MACRO_HELD_MAX) {
        return; // no room: ignore, so a key is never left stuck
    }
    if (IS_MODIFIER_KEYCODE(key)) {
        add_mods(MOD_BIT(key));
    } else {
        add_key(key);
    }
    send_keyboard_report();
}

static void macro_key_up(uint8_t key)
{
    __xdata uint8_t i;

    for (i = 0; i < MACRO_HELD_MAX; i++) {
        if (macro_held[i] == key) {
            macro_held[i] = 0;
            if (IS_MODIFIER_KEYCODE(key)) {
                del_mods(MOD_BIT(key));
            } else {
                del_key(key);
            }
            send_keyboard_report();
        }
    }
}

static void macro_release_all(void)
{
    __xdata uint8_t i;

    macro_tap = 0;
    if (macro_media) {
        macro_media = false;
        host_consumer_send(0);
    }
    for (i = 0; i < MACRO_HELD_MAX; i++) {
        if (macro_held[i]) {
            macro_key_up(macro_held[i]);
        }
    }
}

void app_macro_stop(void)
{
    macro_playing = false;
    macro_release_all();
}

// Size of the instruction at macro_pos, or 0 if the macro ended (or is invalid).
static uint8_t macro_op_len(void)
{
    if (macro_pos + 1 >= APP_MACRO_SIZE) {
        return 0;
    }
    if (app_macros[macro_pos] == APP_MACRO_END || app_macros[macro_pos] > APP_MACRO_MODE) {
        return 0;
    }
    return 2;
}

static void macro_start(uint8_t index)
{
    __xdata uint8_t left = index;

    macro_pos = 0;
    while (left) {
        // find the end (0) of the current macro
        while (macro_pos < APP_MACRO_SIZE && app_macros[macro_pos] != APP_MACRO_END) {
            macro_pos += 2;
        }
        macro_pos++;
        if (macro_pos >= APP_MACRO_SIZE) {
            return;
        }
        left--;
    }
    macro_mode = APP_MODE_ONCE;
    if (macro_op_len() && app_macros[macro_pos] == APP_MACRO_MODE) {
        macro_mode = app_macros[macro_pos + 1];
        macro_pos += 2;
    }
    if (macro_op_len()) {
        macro_playing = true;
        macro_wait    = 0;
        macro_index   = index;
        macro_first   = macro_pos;
    }
}

void app_macro_key(uint8_t index, bool pressed)
{
    if (!macro_playing) {
        if (pressed) {
            macro_start(index);
        }
    } else if (macro_mode == APP_MODE_TOGGLE) {
        if (pressed) {
            app_macro_stop();
        }
    } else if (macro_mode == APP_MODE_HOLD) {
        if (!pressed && index == macro_index) {
            app_macro_stop();
        }
    }
}

static void macro_task(void)
{
    __xdata uint8_t tick = matrix_scan_count();
    __xdata uint8_t step = (uint8_t)(tick - last_tick);
    __xdata uint8_t arg;

    last_tick = tick;

    if (macro_usb != usb_reset_count) {
        // the PC found the keyboard again: nothing may keep playing
        macro_usb = usb_reset_count;
        app_macro_stop();
    }
    if (!macro_playing) {
        return;
    }
    if (macro_wait > step) {
        macro_wait -= step;
        return;
    }
    macro_wait = MACRO_STEP_TICKS;

    if (macro_tap) {
        arg       = macro_tap;
        macro_tap = 0;
        macro_key_up(arg);
        return;
    }
    if (macro_media) {
        macro_media = false;
        host_consumer_send(0);
        return;
    }
    if (!macro_op_len()) {
        macro_release_all();
        if (macro_mode == APP_MODE_HOLD || macro_mode == APP_MODE_TOGGLE) {
            macro_pos = macro_first;
        } else {
            macro_playing = false;
        }
        return;
    }
    arg = app_macros[macro_pos + 1];
    switch (app_macros[macro_pos]) {
        case APP_MACRO_DOWN:
            macro_key_down(arg);
            break;
        case APP_MACRO_UP:
            macro_key_up(arg);
            break;
        case APP_MACRO_TAP:
            macro_key_down(arg);
            macro_tap = arg;
            break;
        case APP_MACRO_DELAY:
            // 1 scan tick = ~4.5 ms; 10 ms = ~2.25 ticks
            macro_wait = (uint16_t)(((uint16_t)arg * 9) >> 2);
            break;
        case APP_MACRO_MEDIA:
            if (IS_CONSUMER_KEYCODE(arg)) {
                macro_media = true;
                host_consumer_send(KEYCODE2CONSUMER(arg));
            }
            break;
    }
    macro_pos += 2;
}

// ------------------------------------------------------------- commands

static void cmd_reply(void)
{
    // Before the reply leaves: the PC may send the next request as soon as it arrives.
    // app_rx is not used any more.
    app_rx_pending = 0;
    usb_send_app(app_tx);
}

static void cmd_info(void)
{
    __xdata uint8_t i;

    app_tx[4]  = APP_PROTOCOL_VERSION;
    app_tx[5]  = APP_FW_MAJOR;
    app_tx[6]  = APP_FW_MINOR;
    app_tx[7]  = MATRIX_ROWS;
    app_tx[8]  = MATRIX_COLS;
    app_tx[9]  = APP_LAYERS;
    app_tx[10] = APP_MACRO_COUNT;
    app_tx[11] = LED_EFFECT_COUNT;
    app_tx[12] = (uint8_t)sizeof(user_settings);
    app_tx[13] = 0;
    app_tx[14] = (uint8_t)(APP_KEYMAP_SIZE & 0xff);
    app_tx[15] = (uint8_t)(APP_KEYMAP_SIZE >> 8);
    app_tx[16] = (uint8_t)(APP_COLORS_SIZE & 0xff);
    app_tx[17] = (uint8_t)(APP_COLORS_SIZE >> 8);
    app_tx[18] = (uint8_t)(APP_MACRO_SIZE & 0xff);
    app_tx[19] = (uint8_t)(APP_MACRO_SIZE >> 8);
    app_tx[20] = 'K';
    app_tx[21] = '5';
    app_tx[22] = '5';
    app_tx[23] = '2';
    for (i = 0; i < APP_NUMBER_SIZE; i++) {
        app_tx[24 + i] = app_number[i];
    }
}

// STATUS compares ~1600 bytes with the flash. It does a few per main loop, so the keys and
// the lights do not wait for it, and replies at the end.
#define STATUS_BYTES_PER_TASK 16

static __xdata bool     status_busy;
static __xdata uint8_t  status_region;
static __xdata uint8_t  status_part;
static __xdata uint16_t status_pos;

static void status_start(void)
{
    status_busy   = true;
    status_region = APP_REGION_KEYMAP; // the settings are compared at the end
    status_part   = 0;
    status_pos    = 0;
}

static void status_finish(void)
{
    status_busy = false;
    if (!settings_is_saved()) {
        app_tx[4] |= 1 << APP_REGION_SETTINGS;
    }
    if (host_rgb_active) {
        app_tx[5] |= 1;
    }
    if (kb_win_locked()) {
        app_tx[5] |= 2;
    }
    cmd_reply();
}

static void status_task(void)
{
    __xdata uint8_t budget = STATUS_BYTES_PER_TASK;
    __xdata uint8_t stored;

    region_flash(status_region, status_part);
    while (budget--) {
        if (records_valid & RECORD_BIT(status_region, status_part)) {
            stored = flash_record_byte(status_pos);
        } else {
            stored = region_default(status_region, status_pos + (status_part ? flash_len : 0));
        }
        if (flash_ptr[status_pos] != stored) {
            app_tx[4] |= (uint8_t)(1 << status_region);
            status_pos = flash_len; // the rest of the record does not matter
        } else {
            status_pos++;
        }
        if (status_pos >= flash_len) {
            status_pos = 0;
            if (++status_part >= REGION_PARTS(status_region)) {
                status_part = 0;
                if (++status_region >= APP_REGION_COUNT) {
                    status_finish();
                }
            }
            return; // the next record on the next call
        }
    }
}

// Stored right away. All zeros means "no number", so it is refused.
static bool cmd_number(void)
{
    __xdata uint8_t i;

    if (app_rx[3] != 'I' || app_rx[4] != 'D' || !(app_rx[5] | app_rx[6] | app_rx[7] | app_rx[8])) {
        return false;
    }
    for (i = 0; i < APP_NUMBER_SIZE; i++) {
        app_number[i] = app_rx[5 + i];
    }
    number_flash();
    flash_record_save();
    return true;
}

// Checks the region/offset/length of the request in app_rx and points region_ptr to its start.
static bool cmd_range(uint8_t max)
{
    __xdata uint16_t off = (uint16_t)app_rx[4] | ((uint16_t)app_rx[5] << 8);

    if (!region_select(app_rx[3]) || app_rx[6] == 0 || app_rx[6] > max) {
        return false;
    }
    if (off >= region_size || app_rx[6] > region_size - off) {
        return false;
    }
    region_ptr += off;
    return true;
}

static void cmd_handle(void)
{
    __xdata uint8_t i;

    for (i = 0; i < APP_REPORT_SIZE; i++) {
        app_tx[i] = 0;
    }
    app_tx[0] = REPORT_ID_APP;
    app_tx[1] = app_rx[1];
    app_tx[2] = app_rx[2];
    app_tx[3] = APP_ERR_ARGS;

    switch (app_rx[1]) {
        case APP_CMD_INFO:
            cmd_info();
            app_tx[3] = APP_OK;
            break;
        case APP_CMD_READ:
            if (cmd_range(APP_READ_MAX)) {
                for (i = 0; i < app_rx[6]; i++) {
                    app_tx[4 + i] = region_ptr[i];
                }
                app_tx[3] = APP_OK;
            }
            break;
        case APP_CMD_WRITE:
            if (cmd_range(APP_WRITE_MAX)) {
                if (app_rx[3] == APP_REGION_MACROS || app_rx[3] == APP_REGION_KEYMAP) {
                    // the macro, or the key that stops it, is being replaced
                    app_macro_stop();
                }
                for (i = 0; i < app_rx[6]; i++) {
                    region_ptr[i] = app_rx[7 + i];
                }
                if (app_rx[3] == APP_REGION_SETTINGS) {
                    settings_clamp();
                }
                app_tx[3] = APP_OK;
            }
            break;
        case APP_CMD_SAVE:
            for (i = 0; i < APP_REGION_COUNT; i++) {
                if (app_rx[3] & (1 << i)) {
                    region_save(i);
                }
            }
            app_tx[3] = APP_OK;
            break;
        case APP_CMD_RESET:
            if (app_rx[3] == 0xA5) {
                app_macro_stop();
                for (i = 0; i < APP_REGION_COUNT; i++) {
                    if (app_rx[4] & (1 << i)) {
                        region_reset(i);
                    }
                }
                app_tx[3] = APP_OK;
            }
            break;
        case APP_CMD_RESTART:
            if (app_rx[3] == 'R' && app_rx[4] == 'S' && app_rx[5] == 'T') {
                app_restart();
            }
            break;
        case APP_CMD_STATUS:
            app_tx[3] = APP_OK;
            status_start();
            return; // status_task() replies
        case APP_CMD_NUMBER:
            if (cmd_number()) {
                app_tx[3] = APP_OK;
            }
            break;
        default:
            app_tx[3] = APP_ERR_COMMAND;
            break;
    }

    cmd_reply();
}

// ---------------------------------------------------------------- general

void app_init(void)
{
    __xdata uint8_t i;

    app_rx_pending = 0;
    status_busy    = false;
    records_valid  = 0;
    macro_playing  = false;
    macro_tap      = 0;
    macro_media    = false;
    macro_wait     = 0;
    macro_usb      = usb_reset_count;
    last_tick      = 0;
    for (i = 0; i < MACRO_HELD_MAX; i++) {
        macro_held[i] = 0;
    }
    // the settings (region 0) are loaded by indicators_start()
    for (i = APP_REGION_KEYMAP; i < APP_REGION_COUNT; i++) {
        region_defaults(i);
        region_load(i);
    }
    for (i = 0; i < APP_NUMBER_SIZE; i++) {
        app_number[i] = 0;
    }
    number_flash();
    flash_record_load();
}

void app_factory_reset(void)
{
    __xdata uint8_t i;

    app_macro_stop();
    for (i = 0; i < APP_REGION_COUNT; i++) {
        region_reset(i); // the number of the keyboard stays
    }
}

// Leaves USB and stops feeding the watchdog (1 s): the chip restarts. If the watchdog
// is disabled in the code options, the jump to 0 does its job.
void app_restart(void)
{
    __xdata uint16_t n, m;

    settings_flush();
    EA = 0;
    indicators_blank();
    USBCON = 0;
    for (n = 0; n < 1500; n++) {
        for (m = 0; m < 1200; m++) {
            __asm__("nop");
        }
    }
    __asm__("ljmp 0x0000");
}

void app_task(void)
{
    if (status_busy) {
        status_task();
    } else if (app_rx_pending) {
        cmd_handle();
    }
    macro_task();
}
