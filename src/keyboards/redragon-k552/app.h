#pragma once

#include "kbdef.h"
#include <stdint.h>

// Base for a configuration app: keymap, colors and macros live in external RAM, can be
// read/changed over USB and saved to flash. The protocol is described
// in docs/keyboards/redragon-k552-app.md.

#define APP_PROTOCOL_VERSION 1
#define APP_FW_MAJOR         1
#define APP_FW_MINOR         0

#define APP_LAYERS       2
#define APP_LED_COUNT    (MATRIX_ROWS * MATRIX_COLS)
#define APP_KEYMAP_SIZE  (APP_LAYERS * MATRIX_ROWS * MATRIX_COLS * 2)
#define APP_COLORS_SIZE  (APP_LED_COUNT * 3)
#define APP_MACRO_SIZE   480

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
};

extern __xdata uint16_t app_keymap[APP_LAYERS][MATRIX_ROWS][MATRIX_COLS];
extern __xdata uint8_t  app_colors[APP_COLORS_SIZE];

void app_init(void);
void app_task(void);
void app_macro_start(uint8_t index);
void app_factory_reset(void);
void app_restart(void);
