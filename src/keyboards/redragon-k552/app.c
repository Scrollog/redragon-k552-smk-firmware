#include "app.h"
#include "layout.h"
#include "matrix.h"
#include "flash.h"
#include "report.h"
#include "settings.h"
#include "usb.h"
#include "watchdog.h"
#include "kb.h"
#include "sh68f90a.h"
#include <stdbool.h>
#include <string.h>

// Tudo aqui roda no loop principal. As variaveis ficam em __xdata porque a RAM
// interna esta no limite. A unica coisa que a interrupcao USB toca e app_rx
// (enquanto app_rx_pending == 0) e app_rx_pending.

__xdata uint16_t app_keymap[APP_LAYERS][MATRIX_ROWS][MATRIX_COLS];
__xdata uint8_t  app_colors[APP_COLORS_SIZE];
static __xdata uint8_t app_macros[APP_MACRO_SIZE];

__xdata uint8_t          app_rx[APP_REPORT_SIZE];
volatile __xdata uint8_t app_rx_pending;
static __xdata uint8_t   app_tx[APP_REPORT_SIZE];

extern void settings_defaults(void);
extern void settings_clamp(void);
extern void indicators_blank(void);

static __xdata uint16_t region_addr;
static __xdata uint16_t region_size;
static __xdata uint8_t *__xdata region_ptr;

// --------------------------------------------------------------- regioes

static bool region_select(uint8_t region)
{
    switch (region) {
        case APP_REGION_SETTINGS:
            region_ptr  = (__xdata uint8_t *)&user_settings;
            region_size = sizeof(user_settings);
            region_addr = FLASH_ADDR_SETTINGS;
            return true;
        case APP_REGION_KEYMAP:
            region_ptr  = (__xdata uint8_t *)app_keymap;
            region_size = APP_KEYMAP_SIZE;
            region_addr = FLASH_ADDR_KEYMAP;
            return true;
        case APP_REGION_COLORS:
            region_ptr  = app_colors;
            region_size = APP_COLORS_SIZE;
            region_addr = FLASH_ADDR_COLORS;
            return true;
        case APP_REGION_MACROS:
            region_ptr  = app_macros;
            region_size = APP_MACRO_SIZE;
            region_addr = FLASH_ADDR_MACROS;
            return true;
        default:
            return false;
    }
}

static void region_defaults(uint8_t region)
{
    __xdata uint8_t  l, r, c;
    __xdata uint16_t n;

    switch (region) {
        case APP_REGION_SETTINGS:
            settings_defaults();
            break;
        case APP_REGION_KEYMAP:
            for (l = 0; l < APP_LAYERS; l++) {
                for (r = 0; r < MATRIX_ROWS; r++) {
                    for (c = 0; c < MATRIX_COLS; c++) {
                        app_keymap[l][r][c] = keymaps[l][r][c];
                    }
                }
            }
            break;
        case APP_REGION_COLORS:
            for (n = 0; n < APP_COLORS_SIZE; n++) {
                app_colors[n] = 255;
            }
            break;
        case APP_REGION_MACROS:
            for (n = 0; n < APP_MACRO_SIZE; n++) {
                app_macros[n] = 0;
            }
            break;
    }
}

static void region_flash(uint8_t region)
{
    region_select(region);
    flash_addr = region_addr;
    flash_ptr  = region_ptr;
    flash_len  = region_size;
}

// ---------------------------------------------------------------- macros

#define MACRO_HELD_MAX 8
#define MACRO_STEP_TICKS 3 // ~13 ms entre passos: o PC precisa ver cada report

static __xdata bool     macro_playing;
static __xdata uint16_t macro_pos;
static __xdata uint16_t macro_wait; // em ticks do scan
static __xdata uint8_t  macro_tap;  // tecla de um TAP esperando ser solta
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
        return; // sem espaco: ignora, para nunca deixar tecla presa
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

static void macro_stop(void)
{
    __xdata uint8_t i;

    macro_playing = false;
    macro_tap     = 0;
    for (i = 0; i < MACRO_HELD_MAX; i++) {
        if (macro_held[i]) {
            macro_key_up(macro_held[i]);
        }
    }
}

// Tamanho da instrucao em macro_pos, ou 0 se a macro acabou (ou e invalida).
static uint8_t macro_op_len(void)
{
    if (macro_pos + 1 >= APP_MACRO_SIZE) {
        return 0;
    }
    if (app_macros[macro_pos] == APP_MACRO_END || app_macros[macro_pos] > APP_MACRO_DELAY) {
        return 0;
    }
    return 2;
}

void app_macro_start(uint8_t index)
{
    __xdata uint8_t left = index;

    if (macro_playing) {
        return;
    }
    macro_pos = 0;
    while (left) {
        // procura o fim (0) da macro atual
        while (macro_pos < APP_MACRO_SIZE && app_macros[macro_pos] != APP_MACRO_END) {
            macro_pos += 2;
        }
        macro_pos++;
        if (macro_pos >= APP_MACRO_SIZE) {
            return;
        }
        left--;
    }
    if (macro_op_len()) {
        macro_playing = true;
        macro_wait    = 0;
        macro_tap     = 0;
    }
}

static void macro_task(void)
{
    __xdata uint8_t tick = matrix_scan_count();
    __xdata uint8_t step = (uint8_t)(tick - last_tick);
    __xdata uint8_t arg;

    last_tick = tick;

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
    if (!macro_op_len()) {
        macro_stop();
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
            // 1 tick do scan = ~4,5 ms; 10 ms = ~2,25 ticks
            macro_wait = (uint16_t)(((uint16_t)arg * 9) >> 2);
            break;
    }
    macro_pos += 2;
}

// ------------------------------------------------------------- comandos

static void cmd_info(void)
{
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
}

// Confere regiao/offset/tamanho do pedido em app_rx e aponta region_ptr para o inicio.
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
                if (app_rx[3] == APP_REGION_MACROS) {
                    macro_stop(); // nao toca uma macro que esta sendo trocada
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
                    region_flash(i);
                    flash_record_save();
#ifdef WATCHDOG_ENABLE
                    CLR_WDT();
#endif
                }
            }
            app_tx[3] = APP_OK;
            break;
        case APP_CMD_RESET:
            if (app_rx[3] == 0xA5) {
                macro_stop();
                for (i = 0; i < APP_REGION_COUNT; i++) {
                    if (app_rx[4] & (1 << i)) {
                        region_defaults(i);
                        region_flash(i);
                        flash_record_erase();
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
        default:
            app_tx[3] = APP_ERR_COMMAND;
            break;
    }

    usb_send_app(app_tx);
    app_rx_pending = 0; // so agora a interrupcao pode receber outro pedido
}

// ----------------------------------------------------------------- geral

void app_init(void)
{
    __xdata uint8_t i;

    app_rx_pending = 0;
    macro_playing  = false;
    macro_tap      = 0;
    macro_wait     = 0;
    last_tick      = 0;
    for (i = 0; i < MACRO_HELD_MAX; i++) {
        macro_held[i] = 0;
    }
    // os ajustes (regiao 0) sao carregados por indicators_start()
    for (i = APP_REGION_KEYMAP; i < APP_REGION_COUNT; i++) {
        region_defaults(i);
        region_flash(i);
        flash_record_load();
    }
}

void app_factory_reset(void)
{
    __xdata uint8_t i;

    macro_stop();
    for (i = 0; i < APP_REGION_COUNT; i++) {
        region_defaults(i);
        region_flash(i);
        flash_record_erase();
    }
}

// Sai do USB e para de alimentar o watchdog (1 s): o chip reinicia. Se o watchdog
// estiver desligado nas opcoes do chip, o salto para 0 faz o papel dele.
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
    if (app_rx_pending) {
        cmd_handle();
    }
    macro_task();
}
