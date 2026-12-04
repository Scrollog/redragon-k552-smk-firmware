#pragma once

#include "kbdef.h"
#include <stdbool.h>
#include <stdint.h>

// Base for a configuration app: keymap, colors and macros live in external RAM, can be
// read/changed over USB and saved to flash. The protocol is described
// in docs/keyboards/redragon-k552-app.md.

#define APP_PROTOCOL_VERSION 2
#define APP_FW_MAJOR         2
#define APP_FW_MINOR         0

#define APP_LAYERS       4
#define APP_LED_COUNT    (MATRIX_ROWS * MATRIX_COLS)
#define APP_KEYMAP_SIZE  (APP_LAYERS * MATRIX_ROWS * MATRIX_COLS * 2)
#define APP_COLORS_SIZE  (APP_LED_COUNT * 3)
#define APP_MACRO_SIZE   480
#define APP_NUMBER_SIZE  4

// memory regions the app can access
enum app_region {
    APP_REGION_SETTINGS = 0,
    APP_REGION_KEYMAP   = 1,
    APP_REGION_COLORS   = 2,
    APP_REGION_MACROS   = 3,
    APP_REGION_COUNT    = 4,
};

enum app_command {
    APP_CMD_INFO    = 0x01,
    APP_CMD_READ    = 0x02, // region, offset16, length
    APP_CMD_WRITE   = 0x03, // region, offset16, length, data
    APP_CMD_SAVE    = 0x04, // region mask (bit n = region n)
    APP_CMD_RESET   = 0x05, // 0xA5, region mask: restore defaults and erase from flash
    APP_CMD_RESTART = 0x06, // 'R' 'S' 'T'
    APP_CMD_STATUS  = 0x07,
    APP_CMD_NUMBER  = 0x08, // 'I' 'D', 4 bytes: the number of this keyboard (kept on reset)
};

enum app_status {
    APP_OK          = 0,
    APP_ERR_COMMAND = 1,
    APP_ERR_ARGS    = 2,
};

#define APP_READ_MAX  28
#define APP_WRITE_MAX 25

// macro instructions; 0 ends the macro (the macro number is its order in the buffer)
enum app_macro_op {
    APP_MACRO_END   = 0,
    APP_MACRO_DOWN  = 1, // key
    APP_MACRO_UP    = 2, // key
    APP_MACRO_TAP   = 3, // key
    APP_MACRO_DELAY = 4, // x 10 ms (approximate)
    APP_MACRO_MEDIA = 5, // media key: press and release
    APP_MACRO_MODE  = 6, // enum app_macro_mode; only as the first step
};

enum app_macro_mode {
    APP_MODE_ONCE   = 0,
    APP_MODE_HOLD   = 1, // repeats while the key is held
    APP_MODE_TOGGLE = 2, // repeats until a macro key is pressed
};

extern __xdata uint16_t app_keymap[APP_LAYERS][MATRIX_ROWS][MATRIX_COLS];
extern __xdata uint8_t  app_colors[APP_COLORS_SIZE];

void app_init(void);
void app_task(void);
void app_macro_key(uint8_t index, bool pressed);
void app_macro_stop(void);
void app_factory_reset(void);
void app_restart(void);

// layouts/default/indicators.c
void indicators_key_pressed(uint8_t row, uint8_t col);
// kb.c
bool kb_win_locked(void);
