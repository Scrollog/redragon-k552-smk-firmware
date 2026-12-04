#include "indicators.h"
#include "kbdef.h"
#include "pwm.h"
#include "settings.h"
#include "matrix.h"
#include "usb.h"
#include "app.h"
#include <string.h>
#ifdef RF_ENABLED
#    include "rf_controller.h"
#endif

// TODO: move these defines out
#define PWM_CLK_DIV         0b010 // PWM_CLK = SYS_CLK / 4
#define PWM_SS_BIT          (1 << 3)
#define PWM_MOD_BIT         (1 << 4)
#define PWM_INT_ENABLE_BIT  (1 << 6)
#define PWM_MODE_ENABLE_BIT (1 << 7)

// A/B TEST: with 1, the LED refresh drives no sink/column (LEDs off).
// Result: ghosts PERSIST with LEDs off -> it is not the LED drive. Turned back on.
#define LED_DRIVE_DISABLE 0

#define LED_ROWS MATRIX_ROWS
#define LED_COLS MATRIX_COLS

#define LED_UL_ROW    LED_ROWS
#define LED_SCAN_ROWS (LED_ROWS)

#define LED_SPEED_DEFAULT    4
#define LED_UL_SPEED_DEFAULT 1
#define LED_SPEED_MIN        1
#define LED_SPEED_MAX        16

#define UL_STATUS_COLS (LED_COLS / 2)

#define LED_BRIGHTNESS_DEFAULT 255
#define LED_BRIGHTNESS_STEP    32
#define LED_BRIGHTNESS_MIN     31 // Fn+space turns them off; the arrow never reaches full dark

#define LED_DUTY(v) (uint16_t)(0x0400u - ((uint16_t)(v) << 2))

#define SCALE_BRI(v)    (uint8_t)(((uint16_t)(uint8_t)(v) * user_settings.led_brightness) >> 8)
#define SCALE_UL_BRI(v) (uint8_t)(((uint16_t)(uint8_t)(v) * user_settings.ul_brightness) >> 8)

typedef enum {
    FX_RADIAL = 0,
    FX_HORIZONTAL,
    FX_VERTICAL,
    FX_SOLID,
    FX_CUSTOM, // one color per key (app_colors)
    FX_BREATHING, // the next three use the solid color
    FX_WAVE,
    FX_REACTIVE, // lights the pressed keys
    FX_COUNT
} led_effect_t;

#define FX_OFF FX_COUNT
_Static_assert(FX_COUNT == LED_EFFECT_COUNT, "LED_EFFECT_COUNT (kbdef.h) deve acompanhar led_effect_t");

#include LED_GEOMETRY_HEADER
_Static_assert(LED_GEOMETRY_ROWS == LED_ROWS && LED_GEOMETRY_COLS == LED_COLS, "generated LED geometry size does not match the key matrix");

static __xdata uint8_t led_fb[LED_ROWS][3][LED_COLS];
static __xdata uint8_t led_ul_fb[3][LED_COLS];

// FX_REACTIVE: light left on each key
static __xdata uint8_t led_heat[LED_ROWS][LED_COLS];

static __xdata uint8_t led_row;
static __xdata uint8_t led_color;

static __xdata uint8_t led_phase;
static __xdata uint8_t ul_phase;
static __xdata uint8_t regen_row;
static __xdata uint8_t regen_col;

// Animation step counter: the ISR only increments regen_tick; the main loop only
// writes regen_done. Each variable has a single writer, so there is no race.
static volatile __xdata uint8_t regen_tick;
static __xdata uint8_t          regen_done;

// limit per call, so key reading in the main loop is not delayed
#define REGEN_MAX_PER_TASK 4

#include "report.h"

__xdata uint8_t rgb_rx_buf[RGB_REPORT_SIZE];
volatile uint8_t host_rgb_pending = 0;
__xdata volatile uint8_t host_rgb_active = 0;
// PC colors are ignored for ~1 s after power up, so the own effect shows first. Counts full
// scans (~4.5 ms each). It was 4000 (~18 s) until version 2.
#define BOOT_IGNORE_RGB_SCANS 220
static __xdata uint16_t boot_ignore_rgb;

// After ~4 s without frames from the PC (SignalRGB closed, PC off), the lights go dark and
// stay dark, like other RGB devices. host_idle counts blocks of 16 scans (~72 ms): the ISR
// adds, the main loop clears (one byte each).
#define HOST_IDLE_LIMIT 70
static volatile __xdata uint8_t host_idle;
static __xdata uint8_t          host_idle_div;

// 1 after the PC stopped sending colors. Cleared by new PC colors, a Fn light key, the app
// changing the settings, or a restart.
static __xdata uint8_t host_dark;

void        indicators_pwm_enable();
void        indicators_pwm_disable();
static void led_regen_one();
static void led_enable_sink();
static void led_set_columns();

void settings_defaults(void)
{
    user_settings.led_effect     = FX_RADIAL;
    user_settings.led_brightness = LED_BRIGHTNESS_DEFAULT;
    user_settings.led_speed      = LED_SPEED_DEFAULT;
    user_settings.ul_effect      = FX_RADIAL;
    user_settings.ul_brightness  = LED_BRIGHTNESS_DEFAULT;
    user_settings.ul_speed       = LED_UL_SPEED_DEFAULT;
    user_settings.led_power      = 1;
    user_settings.led_r          = 255;
    user_settings.led_g          = 255;
    user_settings.led_b          = 255;
}

// Fixes out-of-range values (old flash or app).
void settings_clamp(void)
{
    if (user_settings.led_effect >= FX_COUNT) {
        user_settings.led_effect = FX_RADIAL;
    }
    if (user_settings.led_speed < LED_SPEED_MIN) {
        user_settings.led_speed = LED_SPEED_MIN;
    }
    if (user_settings.led_speed > LED_SPEED_MAX) {
        user_settings.led_speed = LED_SPEED_MAX;
    }
    if (user_settings.ul_effect > FX_OFF) {
        user_settings.ul_effect = FX_OFF;
    }
    if (user_settings.ul_speed < LED_SPEED_MIN) {
        user_settings.ul_speed = LED_SPEED_MIN;
    }
    if (user_settings.ul_speed > LED_SPEED_MAX) {
        user_settings.ul_speed = LED_SPEED_MAX;
    }
    if (user_settings.led_power > 1) {
        user_settings.led_power = 1;
    }
    host_dark = 0; // the app changed the lights: show them
}

// A Fn light key was used: the own effect shows again.
static void lights_changed(uint16_t fields)
{
    host_dark = 0;
    settings_touch(fields);
}

void indicators_factory_reset()
{
    settings_defaults();
    lights_changed(SETTINGS_ALL);
}

void indicators_start()
{
    led_row   = 0;
    led_color = 0;

    led_phase = 0;
    ul_phase  = 0;
    regen_row = 0;
    regen_col = 0;
    regen_tick = 0;
    regen_done = 0;

    // EXPLICITLY INITIALIZE XRAM VARIABLES
    host_rgb_pending = 0;
    host_rgb_active  = 0;
    boot_ignore_rgb  = BOOT_IGNORE_RGB_SCANS;

    host_idle        = 0;
    host_idle_div    = 0;
    host_dark        = 0;

    settings_defaults();
    settings_load();
    settings_clamp();
    settings_mark_saved(); // a corrected value is not an unsaved change

    for (uint8_t r = 0; r < LED_ROWS; r++) {
        for (uint8_t c = 0; c < LED_COLS; c++) {
            led_heat[r][c] = 0;
        }
    }

    indicators_pwm_enable();
}

// Fn+space
void indicators_toggle()
{
    if (host_dark) {
        user_settings.led_power = 1; // dark because the PC stopped: this key turns them on
    } else {
        user_settings.led_power = !user_settings.led_power;
    }
    lights_changed(SETTINGS_FIELD(led_power));
}

void indicators_next_effect()
{
    if (++user_settings.led_effect >= FX_COUNT) {
        user_settings.led_effect = 0;
    }
    user_settings.led_power = 1;
    lights_changed(SETTINGS_FIELD(led_effect) | SETTINGS_FIELD(led_power));
}

void indicators_prev_effect()
{
    if (user_settings.led_effect == 0) {
        user_settings.led_effect = FX_COUNT - 1;
    } else {
        user_settings.led_effect--;
    }
    user_settings.led_power = 1;
    lights_changed(SETTINGS_FIELD(led_effect) | SETTINGS_FIELD(led_power));
}

void indicators_brightness_up()
{
    if (user_settings.led_brightness > (uint8_t)(255 - LED_BRIGHTNESS_STEP)) {
        user_settings.led_brightness = 255;
    } else {
        user_settings.led_brightness = (uint8_t)(user_settings.led_brightness + LED_BRIGHTNESS_STEP);
    }
    lights_changed(SETTINGS_FIELD(led_brightness));
}

void indicators_brightness_down()
{
    if (user_settings.led_brightness < LED_BRIGHTNESS_STEP + LED_BRIGHTNESS_MIN) {
        user_settings.led_brightness = LED_BRIGHTNESS_MIN;
    } else {
        user_settings.led_brightness = (uint8_t)(user_settings.led_brightness - LED_BRIGHTNESS_STEP);
    }
    lights_changed(SETTINGS_FIELD(led_brightness));
}

void indicators_speed_up()
{
    if (user_settings.led_speed < LED_SPEED_MAX) {
        user_settings.led_speed++;
    }
    lights_changed(SETTINGS_FIELD(led_speed));
}

void indicators_speed_down()
{
    if (user_settings.led_speed > LED_SPEED_MIN) {
        user_settings.led_speed--;
    }
    lights_changed(SETTINGS_FIELD(led_speed));
}

void indicators_ul_next_effect()
{
    if (++user_settings.ul_effect > FX_OFF) {
        user_settings.ul_effect = 0;
    }
    lights_changed(SETTINGS_FIELD(ul_effect));
}

void indicators_ul_prev_effect()
{
    if (user_settings.ul_effect == 0) {
        user_settings.ul_effect = FX_OFF;
    } else {
        user_settings.ul_effect--;
    }
    lights_changed(SETTINGS_FIELD(ul_effect));
}

void indicators_ul_brightness_up()
{
    if (user_settings.ul_brightness > (uint8_t)(255 - LED_BRIGHTNESS_STEP)) {
        user_settings.ul_brightness = 255;
    } else {
        user_settings.ul_brightness = (uint8_t)(user_settings.ul_brightness + LED_BRIGHTNESS_STEP);
    }
    lights_changed(SETTINGS_FIELD(ul_brightness));
}

void indicators_ul_brightness_down()
{
    if (user_settings.ul_brightness < LED_BRIGHTNESS_STEP) {
        user_settings.ul_brightness = 0;
    } else {
        user_settings.ul_brightness = (uint8_t)(user_settings.ul_brightness - LED_BRIGHTNESS_STEP);
    }
    lights_changed(SETTINGS_FIELD(ul_brightness));
}

void indicators_ul_speed_up()
{
    if (user_settings.ul_speed < LED_SPEED_MAX) {
        user_settings.ul_speed++;
    }
    lights_changed(SETTINGS_FIELD(ul_speed));
}

void indicators_ul_speed_down()
{
    if (user_settings.ul_speed > LED_SPEED_MIN) {
        user_settings.ul_speed--;
    }
    lights_changed(SETTINGS_FIELD(ul_speed));
}

void indicators_pre_update()
{
    // set all rgb sinks to low (animation step will enable needed ones)
    // P0: R3G(P0_2), R1B(P0_3), R1G(P0_4)
    P0 &= ~(RGB_R3G_P0_2 | RGB_R1B_P0_3 | RGB_R1G_P0_4);
    // P4: R0B(P4_0), R0G(P4_1), R5G(P4_3), R5B(P4_4), R4G(P4_5), R4B(P4_6)
    P4 &= ~(RGB_R0B_P4_0 | RGB_R0G_P4_1 | RGB_R5G_P4_3 | RGB_R5B_P4_4 | RGB_R4G_P4_5 | RGB_R4B_P4_6);
    // P5: R3B(P5_7)
    P5 &= ~(RGB_R3B_P5_7);
    // P6: all the reds P6_0..P6_5 + P6_6(R2B) + P6_7(R2G)
    P6 &= ~(RGB_R0R_P6_0 | RGB_R1R_P6_1 | RGB_R2R_P6_2 | RGB_R3R_P6_3 | RGB_R4R_P6_4 | RGB_R5R_P6_5 | RGB_R2B_P6_6 | RGB_R2G_P6_7);

    indicators_pwm_disable();
}

// Unpacks the RGB frame received from the host (SignalRGB) from the receive buffer
// to the framebuffer. It is a heavy operation (102 iterations in __xdata) and runs in
// the MAIN LOOP, NOT in the PWM interrupt. When it ran in the ISR (as before), every
// frame (~60x/s) made one interrupt run too long, delaying the LED refresh
// at that instant -> flicker sweeping across the rows.
//
// It is a separate (leaf) function on purpose: the temporaries stay in the
// overlay area and use no internal RAM, which is almost full.
// Lock keys show their state: the Caps Lock and Scroll Lock LEDs are dark while those are
// off (PC LED report: bit 1 Caps, bit 2 Scroll), and the Windows key LED is dark while that
// key is locked. The key is found by its code on layer
// 0, so this follows a remapped key. Main loop only. One argument only (row x 17 + column):
// a second one would need internal RAM, which is full.
static bool led_key_dark(uint8_t cell)
{
    __xdata uint16_t code = ((__xdata uint16_t *)app_keymap)[cell];

    if (code == KC_CAPS_LOCK) {
        return !(keyboard_state.led_state & (1 << 1));
    }
    if (code == KC_SCROLL_LOCK) {
        return !(keyboard_state.led_state & (1 << 2));
    }
    if (code == KC_LEFT_GUI || code == KC_RIGHT_GUI) {
        return kb_win_locked();
    }
    return false;
}

// The same rule for colors from the PC. The dark keys are listed before each frame is
// unpacked, and the frame is written already without them: darkening them afterwards let
// them light up for a few milliseconds on every frame (flicker). This is kept apart from
// led_unpack_host_frame() so that one stays a leaf (no internal RAM).
static __xdata bool led_dark_map[LED_ROWS][LED_COLS];

static void led_update_dark_map()
{
    __xdata uint8_t r, c;
    __xdata uint8_t cell = 0;

    for (r = 0; r < LED_ROWS; r++) {
        for (c = 0; c < LED_COLS; c++) {
            led_dark_map[r][c] = led_key_dark(cell);
            cell++;
        }
    }
}

static void led_unpack_host_frame()
{
    __xdata uint8_t *src;
    __xdata uint8_t r;
    __xdata uint8_t c;
    __xdata uint16_t offset;

    if (!host_rgb_pending) {
        return;
    }

    if (boot_ignore_rgb == 0) {
        offset = 0;
        src    = rgb_rx_buf;

        for (r = 0; r < LED_ROWS; r++) {
            for (c = 0; c < LED_COLS; c++) {
                if (led_dark_map[r][c]) {
                    // never written lit, not even for a moment
                    led_fb[r][0][c] = 0;
                    led_fb[r][1][c] = 0;
                    led_fb[r][2][c] = 0;
                    continue;
                }
                led_fb[r][1][c] = SCALE_BRI(src[offset + c]);                  // Green
                led_fb[r][0][c] = SCALE_BRI(src[offset + LED_COLS + c]);       // Red
                led_fb[r][2][c] = SCALE_BRI(src[offset + (LED_COLS * 2) + c]); // Blue
            }
            offset += (LED_COLS * 3);
        }
        host_rgb_active = 1;
        host_idle       = 0;
    }
    host_rgb_pending = 0;
}

void indicators_task()
{
    uint8_t budget = REGEN_MAX_PER_TASK;

    if (host_rgb_pending) {
        led_update_dark_map();
        led_unpack_host_frame();
    }
    if (host_rgb_active) {
        if (host_idle >= HOST_IDLE_LIMIT || usb_suspended) {
            host_rgb_active = 0; // the PC stopped sending colors
            host_dark       = 1;
        } else {
            host_dark = 0;
        }
    }

    // The color math uses __mulint, which keeps parameters in fixed memory shared with the
    // main loop code (overlay area). Inside the ISR it could corrupt
    // the key report; that is why it runs ONLY here.
    while (budget-- && regen_done != regen_tick) {
        regen_done++;
        led_regen_one();
    }
}

bool indicators_update_step(keyboard_state_t *keyboard, uint8_t current_step)
{
    keyboard;
    current_step;

    if (current_step == 0) {
        if (boot_ignore_rgb > 0) {
            boot_ignore_rgb--;
        }
        if ((++host_idle_div & 15) == 0 && host_idle < 255) {
            host_idle++;
        }
    }

    // requests one animation step; the math runs in indicators_task()
    regen_tick++;

#if defined(LED_DRIVE_DISABLE) && LED_DRIVE_DISABLE == 1
    // A/B TEST: drives no LED (neither sink nor column). The scan stays the
    // same. Used to check whether the ghosts go away without the LED drive.
    (void)0;
#else
    if (led_row < LED_ROWS) {
        if (user_settings.led_power) {
            led_enable_sink();
            led_set_columns();
        }
    } else {
        led_enable_sink();
        led_set_columns();
    }
#endif

    if (++led_color >= 3) {
        led_color = 0;
        if (++led_row >= LED_SCAN_ROWS) {
            led_row = 0;
        }
    }

    return false;
}

void indicators_post_update()
{
    PWM00CON &= ~(1 << 5);
    indicators_pwm_enable();
}

// Esc and the up arrow have repeated positions in the matrix (layout.c), and it is not
// known which one has the LED: they are all treated as the same key.
static bool led_same_key(uint8_t row, uint8_t col)
{
    return (row == 0 && col < 2) || (row == 4 && col >= 14);
}

// Key press (main loop).
void indicators_key_pressed(uint8_t row, uint8_t col)
{
    __xdata uint8_t c;

    if (user_settings.led_effect != FX_REACTIVE) {
        return;
    }
    led_heat[row][col] = 255;
    if (led_same_key(row, col)) {
        for (c = 0; c < LED_COLS; c++) {
            if (led_same_key(row, c)) {
                led_heat[row][c] = 255;
            }
        }
    }
}

static bool led_key_held(uint8_t row, uint8_t col)
{
    __xdata uint8_t cols = matrix_get_col(col);

    if (row == 0 && col < 2) {
        cols |= matrix_get_col(col ^ 1);
    } else if (row == 4 && col >= 14) {
        cols = matrix_get_col(14);
        cols |= matrix_get_col(15);
        cols |= matrix_get_col(16);
    }
    return cols & (1 << row);
}

// 0 -> 254 -> 0 while v goes from 0 to 255
static uint8_t led_triangle(uint8_t v)
{
    return (v < 128) ? (uint8_t)(v << 1) : (uint8_t)((uint8_t)(255 - v) << 1);
}

// How bright the current LED is in the effects that use the solid color (0 to 255).
static uint8_t led_level(void)
{
    __xdata uint8_t level;

    switch (user_settings.led_effect) {
        case FX_BREATHING:
            return led_triangle(led_phase);
        case FX_WAVE:
            // a band half the keyboard wide, from left to right
            level = led_triangle((uint8_t)(led_phase - col_hue[regen_col]));
            return (level < 128) ? 0 : (uint8_t)((level - 128) << 1);
        case FX_REACTIVE:
            level = led_heat[regen_row][regen_col];
            if (led_key_held(regen_row, regen_col)) {
                level = 255;
            } else if (level > (uint8_t)(user_settings.led_speed << 1)) {
                level -= (uint8_t)(user_settings.led_speed << 1);
            } else {
                level = 0;
            }
            led_heat[regen_row][regen_col] = level;
            return level;
        default:
            return 255;
    }
}

static void led_regen_one()
{
    static __xdata uint16_t color_pos;
    static __xdata uint8_t  level;

    if (host_rgb_active) {
        return;
    }

    if (regen_row < LED_ROWS) {
        if (host_dark || usb_suspended || led_key_dark((uint8_t)(regen_row * LED_COLS + regen_col))) {
            // decided first, so the LED is never written lit, not even for a moment
            led_fb[regen_row][0][regen_col] = 0;
            led_fb[regen_row][1][regen_col] = 0;
            led_fb[regen_row][2][regen_col] = 0;
        } else if (user_settings.led_effect == FX_SOLID) {
            led_fb[regen_row][0][regen_col] = SCALE_BRI(user_settings.led_r);
            led_fb[regen_row][1][regen_col] = SCALE_BRI(user_settings.led_g);
            led_fb[regen_row][2][regen_col] = SCALE_BRI(user_settings.led_b);
        } else if (user_settings.led_effect == FX_CUSTOM) {
            color_pos = (uint16_t)regen_row * LED_COLS + regen_col;
            color_pos += color_pos << 1; // x3
            led_fb[regen_row][0][regen_col] = SCALE_BRI(app_colors[color_pos]);
            led_fb[regen_row][1][regen_col] = SCALE_BRI(app_colors[color_pos + 1]);
            led_fb[regen_row][2][regen_col] = SCALE_BRI(app_colors[color_pos + 2]);
        } else if (user_settings.led_effect > FX_CUSTOM && user_settings.led_effect < FX_OFF) {
            level = led_level();

            led_fb[regen_row][0][regen_col] = SCALE_BRI(((uint16_t)user_settings.led_r * level) >> 8);
            led_fb[regen_row][1][regen_col] = SCALE_BRI(((uint16_t)user_settings.led_g * level) >> 8);
            led_fb[regen_row][2][regen_col] = SCALE_BRI(((uint16_t)user_settings.led_b * level) >> 8);
        } else if (user_settings.led_effect < FX_OFF) {
            uint8_t h;

            switch (user_settings.led_effect) {
                case FX_HORIZONTAL:
                    h = (uint8_t)(col_hue[regen_col] + led_phase);
                    break;
                case FX_VERTICAL:
                    h = (uint8_t)(row_hue[regen_row] + led_phase);
                    break;
                case FX_RADIAL:
                default:
                    h = (uint8_t)(radial_index[regen_row][regen_col] + led_phase);
                    break;
            }

            if (h < 85) {
                led_fb[regen_row][0][regen_col] = SCALE_BRI(255 - h * 3);
                led_fb[regen_row][1][regen_col] = 0;
                led_fb[regen_row][2][regen_col] = SCALE_BRI(h * 3);
            } else if (h < 170) {
                h                               = (uint8_t)(h - 85);
                led_fb[regen_row][0][regen_col] = 0;
                led_fb[regen_row][1][regen_col] = SCALE_BRI(h * 3);
                led_fb[regen_row][2][regen_col] = SCALE_BRI(255 - h * 3);
            } else {
                h                               = (uint8_t)(h - 170);
                led_fb[regen_row][0][regen_col] = SCALE_BRI(h * 3);
                led_fb[regen_row][1][regen_col] = SCALE_BRI(255 - h * 3);
                led_fb[regen_row][2][regen_col] = 0;
            }
        }
    } else {
        if (user_settings.ul_effect == FX_SOLID) {
            led_ul_fb[0][regen_col] = user_settings.ul_brightness;
            led_ul_fb[1][regen_col] = user_settings.ul_brightness;
            led_ul_fb[2][regen_col] = user_settings.ul_brightness;
        } else if (user_settings.ul_effect < FX_OFF) {
            uint8_t h;
            switch (user_settings.ul_effect) {
                case FX_HORIZONTAL:
                    h = (uint8_t)(col_hue[regen_col] + ul_phase);
                    break;
                case FX_VERTICAL:
                    h = ul_phase;
                    break;
                case FX_RADIAL:
                default: {
                    uint8_t r = (regen_col < (LED_COLS / 2)) ? (uint8_t)((LED_COLS / 2 - 1) - regen_col) : (uint8_t)(regen_col - LED_COLS / 2);
                    h         = (uint8_t)((uint8_t)(r * 36) + ul_phase);
                    break;
                }
            }

            if (h < 85) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(255 - h * 3);
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(h * 3);
            } else if (h < 170) {
                h                       = (uint8_t)(h - 85);
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(h * 3);
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(255 - h * 3);
            } else {
                h                       = (uint8_t)(h - 170);
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(h * 3);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(255 - h * 3);
                led_ul_fb[2][regen_col] = 0;
            }
        } else {
            led_ul_fb[0][regen_col] = 0;
            led_ul_fb[1][regen_col] = 0;
            led_ul_fb[2][regen_col] = 0;
        }

        if (regen_col < UL_STATUS_COLS) {
            if (keyboard_state.led_state & (1 << 1)) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(50);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(120);
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(50);
            } else if (CONN_MODE_SWITCH) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(255);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(180);
                led_ul_fb[2][regen_col] = 0;
#ifdef RF_ENABLED
            } else if (keyboard_state.rf_link == RF_MODE_2_4G) {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(255);
                led_ul_fb[2][regen_col] = 0;
            } else {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(255);
#else
            } else {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = 0;
#endif
            }
        }
    }

    if (++regen_col >= LED_COLS) {
        regen_col = 0;
        regen_row++;
        if (regen_row == LED_UL_ROW) {
            led_phase = (uint8_t)(led_phase + user_settings.led_speed);
        } else if (regen_row >= LED_SCAN_ROWS) {
            ul_phase  = (uint8_t)(ul_phase + user_settings.ul_speed);
            regen_row = 0;
        }
    }
}

static void led_enable_sink()
{
    switch (led_row) {
        case 0:
            if (led_color == 0)
                RGB_R0R = 1;
            else if (led_color == 1)
                RGB_R0G = 1;
            else
                RGB_R0B = 1;
            break;
        case 1:
            if (led_color == 0)
                RGB_R1R = 1;
            else if (led_color == 1)
                RGB_R1G = 1;
            else
                RGB_R1B = 1;
            break;
        case 2:
            if (led_color == 0)
                RGB_R2R = 1;
            else if (led_color == 1)
                RGB_R2G = 1;
            else
                RGB_R2B = 1;
            break;
        case 3:
            if (led_color == 0)
                RGB_R3R = 1;
            else if (led_color == 1)
                RGB_R3G = 1;
            else
                RGB_R3B = 1;
            break;
        case 4:
            if (led_color == 0)
                RGB_R4R = 1;
            else if (led_color == 1)
                RGB_R4G = 1;
            else
                RGB_R4B = 1;
            break;
        case 5:
            if (led_color == 0)
                RGB_R5R = 1;
            else if (led_color == 1)
                RGB_R5G = 1;
            else
                RGB_R5B = 1;
            break;
        case LED_UL_ROW:
            if (led_color == 0)
                RGB_R5R = 1;
            else if (led_color == 1)
                RGB_R5G = 1;
            else
                RGB_R5B = 1;
            break;
    }
}

static void led_set_columns()
{
    __xdata uint8_t *fb = (led_row == LED_UL_ROW) ? led_ul_fb[led_color] : led_fb[led_row][led_color];

    SET_PWM_DUTY_2(LED_PWM_C0, LED_DUTY(fb[0]));
    SET_PWM_DUTY_2(LED_PWM_C1, LED_DUTY(fb[1]));
    SET_PWM_DUTY_2(LED_PWM_C2, LED_DUTY(fb[2]));
    SET_PWM_DUTY_2(LED_PWM_C3, LED_DUTY(fb[3]));
    SET_PWM_DUTY_2(LED_PWM_C4, LED_DUTY(fb[4]));
    SET_PWM_DUTY_2(LED_PWM_C5, LED_DUTY(fb[5]));
    SET_PWM_DUTY_2(LED_PWM_C6, LED_DUTY(fb[6]));
    SET_PWM_DUTY_2(LED_PWM_C7, LED_DUTY(fb[7]));
    SET_PWM_DUTY_2(LED_PWM_C8, LED_DUTY(fb[8]));
    SET_PWM_DUTY_2(LED_PWM_C9, LED_DUTY(fb[9]));
    SET_PWM_DUTY_2(LED_PWM_C10, LED_DUTY(fb[10]));
    SET_PWM_DUTY_2(LED_PWM_C11, LED_DUTY(fb[11]));
    SET_PWM_DUTY_2(LED_PWM_C12, LED_DUTY(fb[12]));
    SET_PWM_DUTY_2(LED_PWM_C13, LED_DUTY(fb[13]));
    SET_PWM_DUTY_2(LED_PWM_C14, LED_DUTY(fb[14]));
    SET_PWM_DUTY_2(LED_PWM_C15, LED_DUTY(fb[15]));
    SET_PWM_DUTY_2(LED_PWM_C16, LED_DUTY(fb[16]));
}

// Turns everything off before restarting (interrupts already disabled).
void indicators_blank(void)
{
    indicators_pre_update();
}

void indicators_pwm_enable()
{
    PWM00CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_INT_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM01CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM02CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM03CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM04CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM05CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM10CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM11CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM12CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM13CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM14CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM15CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM20CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM21CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM22CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM23CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM24CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM25CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM40CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM41CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM42CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
}

void indicators_pwm_disable()
{
    PWM00CON = (uint8_t)(PWM_CLK_DIV);
    PWM01CON = 0;
    PWM02CON = 0;
    PWM03CON = 0;
    PWM04CON = 0;
    PWM05CON = 0;

    PWM10CON = (uint8_t)(PWM_CLK_DIV);
    PWM11CON = 0;
    PWM12CON = 0;
    PWM13CON = 0;
    PWM14CON = 0;
    PWM15CON = 0;

    PWM20CON = (uint8_t)(PWM_CLK_DIV);
    PWM21CON = 0;
    PWM22CON = 0;
    PWM23CON = 0;
    PWM24CON = 0;
    PWM25CON = 0;

    PWM40CON = (uint8_t)(PWM_CLK_DIV);
    PWM41CON = 0;
    PWM42CON = 0;
}
