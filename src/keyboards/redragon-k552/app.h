#pragma once

#include "kbdef.h"
#include <stdint.h>

// Base para um aplicativo de configuracao: teclas, cores e macros ficam em RAM
// externa, podem ser lidas/trocadas por USB e gravadas na flash. O protocolo esta
// descrito em docs/keyboards/redragon-k552-app.md.

#define APP_PROTOCOL_VERSION 1
#define APP_FW_MAJOR         1
#define APP_FW_MINOR         0

#define APP_LAYERS       2
#define APP_LED_COUNT    (MATRIX_ROWS * MATRIX_COLS)
#define APP_KEYMAP_SIZE  (APP_LAYERS * MATRIX_ROWS * MATRIX_COLS * 2)
#define APP_COLORS_SIZE  (APP_LED_COUNT * 3)
#define APP_MACRO_SIZE   480

// regioes de memoria acessiveis pelo aplicativo
enum app_region {
    APP_REGION_SETTINGS = 0,
    APP_REGION_KEYMAP   = 1,
    APP_REGION_COLORS   = 2,
    APP_REGION_MACROS   = 3,
    APP_REGION_COUNT    = 4,
};

enum app_command {
    APP_CMD_INFO    = 0x01,
    APP_CMD_READ    = 0x02, // regiao, offset16, tamanho
    APP_CMD_WRITE   = 0x03, // regiao, offset16, tamanho, dados
    APP_CMD_SAVE    = 0x04, // mascara de regioes (bit n = regiao n)
    APP_CMD_RESET   = 0x05, // 0xA5, mascara de regioes: volta ao padrao e apaga da flash
    APP_CMD_RESTART = 0x06, // 'R' 'S' 'T'
};

enum app_status {
    APP_OK          = 0,
    APP_ERR_COMMAND = 1,
    APP_ERR_ARGS    = 2,
};

#define APP_READ_MAX  28
#define APP_WRITE_MAX 25

// instrucoes de macro; 0 termina a macro (o numero da macro e a ordem no buffer)
enum app_macro_op {
    APP_MACRO_END   = 0,
    APP_MACRO_DOWN  = 1, // tecla
    APP_MACRO_UP    = 2, // tecla
    APP_MACRO_TAP   = 3, // tecla
    APP_MACRO_DELAY = 4, // x 10 ms (aproximado)
};

extern __xdata uint16_t app_keymap[APP_LAYERS][MATRIX_ROWS][MATRIX_COLS];
extern __xdata uint8_t  app_colors[APP_COLORS_SIZE];

void app_init(void);
void app_task(void);
void app_macro_start(uint8_t index);
void app_factory_reset(void);
void app_restart(void);
