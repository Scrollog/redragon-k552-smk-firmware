#include "kbdef.h"
#include "layout.h"
#include "user_layout.h"
#include "report.h"
#include <stdint.h>

// clang-format off

/* Redragon K552 TKL ABNT2 Matrix (6 Rows x 17 Columns)
 * Physical matrix mapping to logical keys.
 */
/* Redragon K552 TKL ABNT2 Matrix (6 Rows x 17 Columns) */
#define LAYOUT_K552( \
    K00, K01, K02, K03, K04, K05, K06, K07, K08, K09, K0A, K0B, K0C, K0D, K0E, K0F, K0G, \
    K10, K11, K12, K13, K14, K15, K16, K17, K18, K19, K1A, K1B, K1C, K1D, K1E, K1F, K1G, \
    K20, K21, K22, K23, K24, K25, K26, K27, K28, K29, K2A, K2B, K2C, K2D, K2E, K2F, K2G, \
    K30, K31, K32, K33, K34, K35, K36, K37, K38, K39, K3A, K3B, K3C, K3D, K3E, K3F, K3G, \
    K40, K41, K42, K43, K44, K45, K46, K47, K48, K49, K4A, K4B, K4C, K4D, K4E, K4F, K4G, \
    K50, K51, K52, K53, K54, K55, K56, K57, K58, K59, K5A, K5B, K5C, K5D, K5E, K5F, K5G  \
) { \
    { K00, K01, K02, K03, K04, K05, K06, K07, K08, K09, K0A, K0B, K0C, K0D, K0E, K0F, K0G }, \
    { K10, K11, K12, K13, K14, K15, K16, K17, K18, K19, K1A, K1B, K1C, K1D, K1E, K1F, K1G }, \
    { K20, K21, K22, K23, K24, K25, K26, K27, K28, K29, K2A, K2B, K2C, K2D, K2E, K2F, K2G }, \
    { K30, K31, K32, K33, K34, K35, K36, K37, K38, K39, K3A, K3B, K3C, K3D, K3E, K3F, K3G }, \
    { K40, K41, K42, K43, K44, K45, K46, K47, K48, K49, K4A, K4B, K4C, K4D, K4E, K4F, K4G }, \
    { K50, K51, K52, K53, K54, K55, K56, K57, K58, K59, K5A, K5B, K5C, K5D, K5E, K5F, K5G }  \
}

#define ROW_EMPTY { _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______ }
#define LAYER_EMPTY { ROW_EMPTY, ROW_EMPTY, ROW_EMPTY, ROW_EMPTY, ROW_EMPTY, ROW_EMPTY }

// Layer names
#define _WIN_BL 0
#define _WIN_FL 1

const uint16_t keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
/* Keymap _WIN_BL: Base Layer (ABNT2) */
    [_WIN_BL] = LAYOUT_K552(
        // Row 0: F-keys shifted right by 1. Esc mapped to both 0 and 1 just in case. F12 at 13, PSCR at 14, SCRLK at 15, PAUS at 16.
        KC_ESC,  KC_ESC,  KC_F1,   KC_F2,   KC_F3,   KC_F4,   KC_F5,   KC_F6,   KC_F7,   KC_F8,   KC_F9,   KC_F10,  KC_F11,  KC_F12,  KC_PSCR, KC_SCROLL_LOCK, KC_PAUS,
        
        // Row 1: Numbers (confirmed working)
        KC_GRV,  KC_1,    KC_2,    KC_3,    KC_4,    KC_5,    KC_6,    KC_7,    KC_8,    KC_9,    KC_0,    KC_MINS, KC_EQL,  KC_BSPC, KC_INS,  KC_HOME, KC_PGUP,
        
        // Row 2: QWERTY (confirmed working)
        KC_TAB,  KC_Q,    KC_W,    KC_E,    KC_R,    KC_T,    KC_Y,    KC_U,    KC_I,    KC_O,    KC_P,    KC_LBRC, KC_RBRC, KC_BSLS, KC_DEL,  KC_END,  KC_PGDN,
        
        // Row 3: ASDF (confirmed working) - Added KC_PAUS to empty spaces just in case
        KC_CAPS, KC_A,    KC_S,    KC_D,    KC_F,    KC_G,    KC_H,    KC_J,    KC_K,    KC_L,    KC_SCLN, KC_QUOT, KC_NUHS, KC_ENT,  KC_PAUS, KC_PAUS, KC_PAUS,
        
        // Row 4: ZXCV - Shifted left. LShift is Col 0. Z is Col 1. RShift is Col 13. Up is Col 14. Added KC_NUBS (\|) and KC_INT1 (/?). Added KC_UP to empty spaces.
        KC_LSFT, KC_Z,    KC_X,    KC_C,    KC_V,    KC_B,    KC_N,    KC_M,    KC_COMM, KC_DOT,  KC_SLSH, KC_NUBS, KC_INT1, KC_RSFT, KC_UP,   KC_UP,   KC_UP,
        
        // Row 5: Spacebar. RCtrl is Col 13, Left is Col 14, Down is Col 15, Right is Col 16.
        KC_LCTL, KC_LGUI, KC_LALT, KC_NO,   KC_NO,   KC_SPC,  KC_NO,   KC_NO,   KC_RALT, MO(_WIN_FL), KC_APP, KC_NO, KC_NO,   KC_RCTL, KC_LEFT, KC_DOWN, KC_RGHT
    ),

    /* Keymap _WIN_FL: Function Layer */
    [_WIN_FL] = LAYOUT_K552(
        // Esc = restart the keyboard; F1..F12 = as printed on the keys
        KB_RESTART, KB_RESTART, KC_MY_COMPUTER, KC_WWW_HOME, KC_CALCULATOR, KC_MEDIA_SELECT, KC_MEDIA_PREV_TRACK, KC_MEDIA_NEXT_TRACK, KC_MEDIA_PLAY_PAUSE, KC_MEDIA_STOP, KC_AUDIO_MUTE, KC_AUDIO_VOL_DOWN, KC_AUDIO_VOL_UP, KC_MAIL, _______, _______, _______,
        // Insert = next effect
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, RGB_FX_NEXT, _______, _______,
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______,
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______,
        // Up = more brightness
        _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, _______, RGB_BRI_UP, RGB_BRI_UP, RGB_BRI_UP,
        // Windows = lock; space = LEDs; left/right = speed; down = less brightness
        _______, KB_WIN_LOCK, _______, _______, _______, KB_LED_TOG, _______, _______, _______, _______, _______, _______, _______, _______, RGB_SPD_DN, RGB_BRI_DN, RGB_SPD_UP
    ),

    // Free layers: everything comes from the base layer until the app changes it.
    [2] = LAYER_EMPTY,
    [3] = LAYER_EMPTY,
};

// clang-format on

bool layout_process_record(uint16_t keycode, bool key_pressed)
{
    (void)keycode;
    (void)key_pressed;
    return true;
}
