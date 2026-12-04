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

// Diagnostico de fantasma: silencia o flood de "KEY:" no console (preservando o
// atraso que corrige a sticky key) para o dump nao ser corrompido por overflow.
#define GHOST_DIAG_QUIET 1

void animation_step(uint8_t current_step);

// Espera entre baixar a coluna e ler as linhas. O teclado pode definir a sua em
// kbdef.h (o K552 espera as linhas se recuperarem antes, em user_matrix_pre_scan).
#ifndef MATRIX_SETTLE_US
#    define MATRIX_SETTLE_US 30
#endif

// ------------------------------------------------------------------
// Ghost diagnostics (DEBUG only).
//
// Cada coluna e lida DUAS vezes (s1,s2) no scan com oversampling. Quando as
// duas leituras DISCORDAM numa linha (s1 ^ s2), isso e exatamente um evento
// transitorio: a linha "piscou" entre uma leitura e outra -> e a assinatura do
// acoplamento capacitivo que causa os fantasmas. Aqui contamos esses eventos
// cruzando (coluna x linha) para descobrir, com dados reais, ONDE eles ocorrem
// (a hipotese diz linhas 0/1). A tabela e despejada pelo console USB.
// ------------------------------------------------------------------
#if DEBUG == 1 && GHOST_DIAG == 1
#    define GHOST_DUMP_SCANS 3000 // varreduras completas entre dumps
#    define GHOST_SLOW_EXTRA_US 10 // tempo extra ate a segunda leitura

// Trigger de hardware para captura no ESP32: P7_4 sobe durante a leitura da
// coluna alvo e desce ao fim. Solda-se P7_4 (trigger) + P7_0 (sense medida,
// linha 0) + GND. Coluna 15 e a que mais gera fantasma em r0 (P7_0).
#    define GHOST_TRIG_COL 15
#    define GHOST_TRIG_BIT 0x10 // P7_4

// Duas amostras por coluna: RAPIDA (MATRIX_SETTLE_US) e LENTA (+10us). Nas linhas 0/1/2 nao
// ha tecla real no teste asd+jkl, entao qualquer leitura BAIXA la e fantasma.
// Classificamos pela hora do aparecimento:
//   ghost_dc  = ja estava baixo na leitura rapida  -> acoplamento DC/resistivo
//   ghost_cap = alto no rapido, baixo no lento      -> acoplamento capacitivo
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
// estado ja filtrado e as duas varreduras anteriores (so a ISR do scan usa)
static __xdata matrix_col_t   matrix_stable[MATRIX_COLS];
static __xdata matrix_col_t   matrix_hist1[MATRIX_COLS];
static __xdata matrix_col_t   matrix_hist2[MATRIX_COLS];
volatile bool                 matrix_updated;

uint8_t action_layer;

// Mapa de teclas: fixo na flash, ou em RAM quando o teclado aceita troca por USB.
#ifdef KB_APP_PROTOCOL
#    define KEYMAP        app_keymap
#    define KEYMAP_LAYERS APP_LAYERS
#else
#    define KEYMAP keymaps
#endif

// Codigo que cada tecla enviou ao ser apertada: ao soltar usa o mesmo, mesmo que a
// camada (Fn) ou o mapa tenha mudado no meio. Assim nenhuma tecla fica presa.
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
    } else {
        qcode                  = pressed_code[row][col];
        pressed_code[row][col] = KC_NO;
    }

    // FIXME: this debug statement causes a delay which has a sideffect of fixing
    // a sticky-key problem for the last row of keys (report is unsent on key-up)
    //
    // Durante o diagnostico de fantasma o flood de "KEY:" estoura o ring do
    // console e corrompe o dump. Silenciamos o texto mas preservamos o atraso
    // (que e o que corrige a sticky key) com um delay equivalente.
#if defined(GHOST_DIAG_QUIET) && GHOST_DIAG_QUIET == 1
    delay_us(150);
    (void)qcode;
#else
    dprintf("KEY: 0x%04x %s\r\n", qcode, pressed ? "UP" : "DOWN");
#endif

    if (IS_QK_MOMENTARY(qcode)) {
        if (pressed) {
            action_layer = QK_MOMENTARY_GET_LAYER(qcode);
#ifdef KEYMAP_LAYERS
            if (action_layer >= KEYMAP_LAYERS) {
                action_layer = 0; // mapa trocado pelo aplicativo: camada inexistente
            }
#endif
        } else {
            action_layer = 0;
        }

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

    // Sempre executa o scan para que CADA passo da interrupcao tenha a mesma
    // duracao -- assim o tempo de exibicao de cada cor no refresh multiplexado
    // fica uniforme e o brilho dos LEDs nao "treme". Antes o scan era feito so
    // em alguns passos (quando !matrix_updated), deixando esses passos mais
    // longos que os outros e causando variacao de brilho.
    user_matrix_pre_scan(current_step);

    // Espera a coluna selecionada puxar as linhas das teclas apertadas. Uma tecla
    // real e um caminho de baixa impedancia e responde rapido.
#if DEBUG == 1 && GHOST_DIAG == 1
    if (current_step == GHOST_TRIG_COL) P7 |= GHOST_TRIG_BIT; // trigger ESP32 alto
#endif
    delay_us(MATRIX_SETTLE_US);

    uint8_t column_state = user_matrix_scan_col(current_step);

#if DEBUG == 1 && GHOST_DIAG == 1
    // segunda leitura, mais tarde: so para o diagnostico dc/cap
    uint8_t sfast = column_state;
    delay_us(GHOST_SLOW_EXTRA_US);
    uint8_t sslow = user_matrix_scan_col(current_step);
    if (current_step == GHOST_TRIG_COL) P7 &= (uint8_t)~GHOST_TRIG_BIT; // trigger baixo
#endif

#if DEBUG == 1 && GHOST_DIAG == 1
    // Diagnostico: nas linhas 0/1/2 nao ha tecla real no teste asd+jkl, entao
    // qualquer '0' (baixo) e fantasma. Classifica pela hora do aparecimento
    // para saber se timing resolve (capacitivo) ou nao (DC/resistivo).
    {
        uint8_t ph_fast = (uint8_t)(~sfast) & 0x07; // linhas 0-2 baixas ja no rapido
        uint8_t ph_slow = (uint8_t)(~sslow) & 0x07; // linhas 0-2 baixas no lento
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

    // Debounce: uma tecla so muda de estado depois de 3 varreduras seguidas iguais
    // (cada varredura leva uns 3 ms). Cada linha e tratada separada: ruido numa tecla
    // nao atrasa as outras. Roda em toda varredura, mesmo com o loop principal ocupado.
    {
        matrix_col_t raw    = ~column_state;
        matrix_col_t all_on = raw & matrix_hist1[current_step] & matrix_hist2[current_step];
        matrix_col_t any_on = raw | matrix_hist1[current_step] | matrix_hist2[current_step];

        matrix_hist2[current_step]  = matrix_hist1[current_step];
        matrix_hist1[current_step]  = raw;
        matrix_stable[current_step] = (matrix_stable[current_step] | all_on) & any_on;
    }

    // Copia sempre. Antes so copiava depois que o loop principal lia a varredura:
    // se ele sempre terminasse depois do passo da coluna, as primeiras colunas
    // nunca eram atualizadas e a tecla se perdia. Cada coluna e um unico byte e
    // matrix_task() le cada uma uma vez so ao processar, entao nao ha leitura pela metade.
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
// Despeja a tabela de transitorios pelo console USB e zera os contadores.
// Roda no loop principal (fora da ISR). Imprime uma linha por chamada (uma
// linha por chamada da task) para nao estourar o ring buffer do console de
// uma vez -- console_task drena poucos bytes por iteracao.
void ghost_diag_task(void)
{
    static __xdata uint8_t dump_state; // 0 = ocioso/cabecalho; 1..ROWS = linhas; ROWS+1 = reset
    static __xdata bool    dumping;

    if (!dumping) {
        if (ghost_scans < GHOST_DUMP_SCANS) {
            return; // ainda coletando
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

    // fim do ciclo: zera contadores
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
