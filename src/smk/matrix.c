#include "matrix.h"
#include "report.h"
#include "debug.h"
#include "layout.h"
#include "user_layout.h"
#include "kb.h"
#include "indicators.h"
#include "user_matrix.h"
#include "kbdef.h"
#include "host.h"
#include "delay.h"
#ifdef KB_APP_PROTOCOL
#    include "app.h"
#endif
#include <stdlib.h>
#include <stdbool.h>

// Ghost diagnostics: silences the "KEY:" flood on the console (keeping the delay
// that fixes the sticky key) so the dump is not corrupted by overflow.
#define GHOST_DIAG_QUIET 1

void animation_step(uint8_t current_step);

// Wait between lowering the column and reading the rows. A keyboard can set its own in
// kbdef.h (the K552 waits for the rows to recover earlier, in user_matrix_pre_scan).
#ifndef MATRIX_SETTLE_US
#    define MATRIX_SETTLE_US 30
#endif

// ------------------------------------------------------------------
// Ghost diagnostics (DEBUG only).
//
// Each column is read TWICE (s1,s2) in the oversampling scan. When the two
// reads DISAGREE on a row (s1 ^ s2), that is exactly a transient event:
// the row "blinked" between one read and the other -> the signature of the
// capacitive coupling that causes the ghosts. Here we count these events
// per (column x row) to find out, with real data, WHERE they happen
// (the hypothesis says rows 0/1). The table is dumped on the USB console.
// ------------------------------------------------------------------
#if DEBUG == 1 && GHOST_DIAG == 1
#    define GHOST_DUMP_SCANS 3000 // full scans between dumps
#    define GHOST_SLOW_EXTRA_US 10 // extra time until the second read

// Hardware trigger for ESP32 capture: P7_4 rises while the target column is
// read and falls at the end. Solder P7_4 (trigger) + P7_0 (measured sense,
// row 0) + GND. Column 15 causes the most ghosts on r0 (P7_0).
#    define GHOST_TRIG_COL 15
#    define GHOST_TRIG_BIT 0x10 // P7_4

// Two samples per column: FAST (MATRIX_SETTLE_US) and SLOW (+10us). Rows 0/1/2 have
// no real key in the asd+jkl test, so any LOW read there is a ghost.
// Classified by when it shows up:
//   ghost_dc  = already low in the fast read  -> DC/resistive coupling
//   ghost_cap = high in fast, low in slow     -> capacitive coupling
static __xdata uint8_t           ghost_dc[MATRIX_COLS][3];
static __xdata uint8_t           ghost_cap[MATRIX_COLS][3];
static volatile __xdata uint16_t ghost_phantoms;
static volatile __xdata uint16_t ghost_scans;

void ghost_diag_task(void);
#endif

typedef uint8_t matrix_col_t;

volatile uint8_t current_step;

volatile __xdata matrix_col_t matrix[MATRIX_COLS];
__xdata matrix_col_t          matrix_previous[MATRIX_COLS];
// filtered state and the two previous scans (used only by the scan ISR)
static __xdata matrix_col_t   matrix_stable[MATRIX_COLS];
static __xdata matrix_col_t   matrix_hist1[MATRIX_COLS];
static __xdata matrix_col_t   matrix_hist2[MATRIX_COLS];
volatile bool                 matrix_updated;

uint8_t action_layer;

// Keymap: fixed in flash, or in RAM when the keyboard accepts changes over USB.
#ifdef KB_APP_PROTOCOL
#    define KEYMAP        app_keymap
#    define KEYMAP_LAYERS APP_LAYERS
#else
#    define KEYMAP keymaps
#endif

// Code each key sent when pressed: releasing uses the same one, even if the layer (Fn)
// or the keymap changed in between. This way no key gets stuck.
static __xdata uint16_t pressed_code[MATRIX_ROWS][MATRIX_COLS];

static volatile __xdata uint8_t scan_count;

uint8_t matrix_scan_count(void)
{
    return scan_count;
}

void matrix_init()
{
    current_step   = 0;
    matrix_updated = false;
    action_layer   = 0;
    scan_count     = 0;

    for (uint8_t r = 0; r < MATRIX_ROWS; r++) {
        for (uint8_t c = 0; c < MATRIX_COLS; c++) {
            pressed_code[r][c] = KC_NO;
        }
    }

    for (int i = 0; i < MATRIX_COLS; i++) {
        matrix[i]          = 0;
        matrix_previous[i] = 0;
        matrix_stable[i]   = 0;
        matrix_hist1[i]    = 0;
        matrix_hist2[i]    = 0;
    }
}

matrix_col_t matrix_get_col(uint8_t col)
{
    return matrix[col];
}

matrix_col_t matrix_can_read()
{
    return matrix_updated;
}

// Highest layer whose Fn key is still held (0 = none).
static uint8_t held_layer(void)
{
    __xdata uint8_t r, c, layer;
    __xdata uint8_t top = 0;

    for (r = 0; r < MATRIX_ROWS; r++) {
        for (c = 0; c < MATRIX_COLS; c++) {
            if (IS_QK_MOMENTARY(pressed_code[r][c])) {
                layer = QK_MOMENTARY_GET_LAYER(pressed_code[r][c]);
#ifdef KEYMAP_LAYERS
                if (layer >= KEYMAP_LAYERS) {
                    continue; // layer does not exist
                }
#endif
                if (layer > top) {
                    top = layer;
                }
            }
        }
    }
    return top;
}

void process_key_state(uint8_t row, uint8_t col, bool pressed)
{
    uint16_t qcode;

    if (pressed) {
        qcode = KEYMAP[0][row][col];
        if (action_layer && !IS_QK_MOMENTARY(qcode)) {
            uint16_t acode = KEYMAP[action_layer][row][col];

            if (acode != KC_TRANSPARENT) {
                qcode = acode;
            }
        }
        pressed_code[row][col] = qcode;
#ifdef KB_APP_PROTOCOL
        indicators_key_pressed(row, col);
#endif
    } else {
        qcode                  = pressed_code[row][col];
        pressed_code[row][col] = KC_NO;
    }

    // FIXME: this debug statement causes a delay which has a sideffect of fixing
    // a sticky-key problem for the last row of keys (report is unsent on key-up)
    //
    // During ghost diagnostics the "KEY:" flood overflows the console ring
    // and corrupts the dump. We silence the text but keep the delay
    // (which is what fixes the sticky key) with an equivalent delay.
#if defined(GHOST_DIAG_QUIET) && GHOST_DIAG_QUIET == 1
    delay_us(150);
    (void)qcode;
#else
    dprintf("KEY: 0x%04x %s\r\n", qcode, pressed ? "UP" : "DOWN");
#endif

    if (IS_QK_MOMENTARY(qcode)) {
        action_layer = held_layer();

        dprintf("CHANGED LAYER: %d\r\n", action_layer);
        return;
    }

    if (qcode == KC_NO) {
        return;
    }

    if (!kb_process_record(qcode, pressed)) {
        return;
    }

    if (!layout_process_record(qcode, pressed)) {
        return;
    }

    if (IS_MODIFIER_KEYCODE(qcode)) {
        if (pressed) {
            add_mods(MOD_BIT((uint8_t)(qcode & 0xFF)));
        } else {
            del_mods(MOD_BIT((uint8_t)(qcode & 0xFF)));
        }

        send_keyboard_report();
        return;
    }

    if (IS_BASIC_KEYCODE(qcode)) {
        if (pressed) {
            add_key((uint8_t)(qcode & 0xFF));
        } else {
            del_key((uint8_t)(qcode & 0xFF));
        }

        send_keyboard_report();
        return;
    } else if (IS_SYSTEM_KEYCODE(qcode)) {
        if (pressed) {
            host_system_send(KEYCODE2SYSTEM(qcode));
        } else {
            host_system_send(0);
        }
        return;
    } else if (IS_CONSUMER_KEYCODE(qcode)) {
        if (pressed) {
            host_consumer_send(KEYCODE2CONSUMER(qcode));
        } else {
            host_consumer_send(0);
        }
        return;
    }

    dprintf("UNRECOGNIZED KEY: 0x%04x\r\n", qcode);
}

uint8_t matrix_task()
{
    if (!matrix_can_read()) {
        return false;
    }

    __xdata bool matrix_changed = false;

    for (uint8_t col = 0; col < MATRIX_COLS && !matrix_changed; col++) {
        matrix_changed |= matrix_previous[col] ^ matrix_get_col(col);
    }

    // short-circuit the complete matrix processing if it is not necessary
    if (!matrix_changed) {
        matrix_updated = false;
        return matrix_changed;
    }

    for (uint8_t col = 0; col < MATRIX_COLS; col++) {
        __xdata const matrix_col_t current_col = matrix_get_col(col);
        __xdata const matrix_col_t col_changes = current_col ^ matrix_previous[col];

        if (!col_changes) {
            continue;
        }

        __xdata matrix_col_t row_mask = 1;

        for (uint8_t row = 0; row < MATRIX_ROWS; row++, row_mask <<= 1) {
            if (col_changes & row_mask) {
                __xdata const bool key_pressed = current_col & row_mask;

                process_key_state(row, col, key_pressed);
            }
        }

        matrix_previous[col] = current_col;
    }

    matrix_updated = false;
    return matrix_changed;
}

void matrix_scan_step()
{
    indicators_pre_update();

    // Always run the scan so that EVERY interrupt step takes the same time --
    // this way the display time of each color in the multiplexed refresh is
    // uniform and the LED brightness does not "shake". Before, the scan ran only
    // on some steps (when !matrix_updated), making those steps longer than
    // the others and causing brightness changes.
    user_matrix_pre_scan(current_step);

    // Wait for the selected column to pull the rows of the pressed keys. A real key
    // is a low impedance path and responds fast.
#if DEBUG == 1 && GHOST_DIAG == 1
    if (current_step == GHOST_TRIG_COL) P7 |= GHOST_TRIG_BIT; // ESP32 trigger high
#endif
    delay_us(MATRIX_SETTLE_US);

    uint8_t column_state = user_matrix_scan_col(current_step);

#if DEBUG == 1 && GHOST_DIAG == 1
    // second read, later: only for the dc/cap diagnostics
    uint8_t sfast = column_state;
    delay_us(GHOST_SLOW_EXTRA_US);
    uint8_t sslow = user_matrix_scan_col(current_step);
    if (current_step == GHOST_TRIG_COL) P7 &= (uint8_t)~GHOST_TRIG_BIT; // trigger low
#endif

#if DEBUG == 1 && GHOST_DIAG == 1
    // Diagnostics: rows 0/1/2 have no real key in the asd+jkl test, so
    // any '0' (low) is a ghost. Classified by when it shows up, to
    // know whether timing solves it (capacitive) or not (DC/resistive).
    {
        uint8_t ph_fast = (uint8_t)(~sfast) & 0x07; // rows 0-2 already low in the fast read
        uint8_t ph_slow = (uint8_t)(~sslow) & 0x07; // rows 0-2 low in the slow read
        uint8_t rm      = 1;
        for (uint8_t r = 0; r < 3; r++, rm <<= 1) {
            if (ph_slow & rm) {
                if (ph_fast & rm) {
                    if (ghost_dc[current_step][r] < 255) ghost_dc[current_step][r]++;
                } else {
                    if (ghost_cap[current_step][r] < 255) ghost_cap[current_step][r]++;
                }
                ghost_phantoms++;
            }
        }
        if (current_step == MATRIX_COLS - 1) {
            ghost_scans++;
        }
    }
#endif

    user_matrix_post_scan();

    // Debounce: a key only changes state after 3 equal scans in a row (each scan takes
    // about 3 ms). Each row is handled separately: noise on one key does not delay the
    // others. Runs on every scan, even when the main loop is busy.
    {
        matrix_col_t raw    = ~column_state;
        matrix_col_t all_on = raw & matrix_hist1[current_step] & matrix_hist2[current_step];
        matrix_col_t any_on = raw | matrix_hist1[current_step] | matrix_hist2[current_step];

        matrix_hist2[current_step]  = matrix_hist1[current_step];
        matrix_hist1[current_step]  = raw;
        matrix_stable[current_step] = (matrix_stable[current_step] | all_on) & any_on;
    }

    // Always copy. Before, it only copied after the main loop had read the scan: if the
    // loop always finished after the column's step, the first columns were
    // never updated and the key was lost. Each column is a single byte and
    // matrix_task() reads each one only once when processing, so no read is half done.
    matrix[current_step] = matrix_stable[current_step];

    // rgb led matrix animation
    indicators_update_step(&keyboard_state, current_step);

    // move step
    if (current_step < MATRIX_COLS - 1) {
        current_step++;
    } else {
        current_step   = 0;
        matrix_updated = true;
        scan_count++;
    }

    indicators_post_update();
}

#if DEBUG == 1 && GHOST_DIAG == 1
// Dumps the transient table on the USB console and clears the counters.
// Runs in the main loop (outside the ISR). Prints one line per call (one
// line per task call) so the console ring buffer does not overflow all
// at once -- console_task drains a few bytes per iteration.
void ghost_diag_task(void)
{
    static __xdata uint8_t dump_state; // 0 = idle/header; 1..ROWS = rows; ROWS+1 = reset
    static __xdata bool    dumping;

    if (!dumping) {
        if (ghost_scans < GHOST_DUMP_SCANS) {
            return; // still collecting
        }
        dumping    = true;
        dump_state = 0;
    }

    if (dump_state == 0) {
        dprintf("GHOST scans=%u phantoms=%u (dc=low-at-first-read cap=low-only-10us-later)\r\n",
                (uint16_t)ghost_scans, (uint16_t)ghost_phantoms);
        dump_state++;
        return;
    }

    if (dump_state <= 3) {
        uint8_t row = (uint8_t)(dump_state - 1);
        dprintf("r%u dc:", (uint16_t)row);
        for (uint8_t c = 0; c < MATRIX_COLS; c++) {
            if (ghost_dc[c][row]) dprintf(" c%u=%u", (uint16_t)c, (uint16_t)ghost_dc[c][row]);
        }
        dprintf(" | cap:");
        for (uint8_t c = 0; c < MATRIX_COLS; c++) {
            if (ghost_cap[c][row]) dprintf(" c%u=%u", (uint16_t)c, (uint16_t)ghost_cap[c][row]);
        }
        dprintf("\r\n");
        dump_state++;
        return;
    }

    // end of the cycle: clear the counters
    for (uint8_t c = 0; c < MATRIX_COLS; c++) {
        for (uint8_t r = 0; r < 3; r++) {
            ghost_dc[c][r]  = 0;
            ghost_cap[c][r] = 0;
        }
    }
    ghost_phantoms = 0;
    ghost_scans    = 0;
    dumping        = false;
    dump_state     = 0;
}
#endif
