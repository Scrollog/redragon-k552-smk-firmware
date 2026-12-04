#pragma once

#include "sh68f90a.h"
#include "keycodes.h"

#define MATRIX_ROWS 6
#define MATRIX_COLS 17

// as linhas ja foram recuperadas em user_matrix_pre_scan; basta a coluna assentar
#define MATRIX_SETTLE_US 10

// Row Pin Bits
#define KB_R0_P7_0 _P7_0
#define KB_R1_P7_1 _P7_1
#define KB_R2_P7_2 _P7_2
#define KB_R3_P7_3 _P7_3
#define KB_R4_P5_3 _P5_3
#define KB_R5_P5_4 _P5_4

// Row Pins
#define KB_R0 P7_0
#define KB_R1 P7_1
#define KB_R2 P7_2
#define KB_R3 P7_3
#define KB_R4 P5_3
#define KB_R5 P5_4

// Column Pin Bits
#define KB_C0_P5_0  _P5_0
#define KB_C1_P5_1  _P5_1
#define KB_C2_P5_2  _P5_2
#define KB_C3_P3_5  _P3_5
#define KB_C4_P3_4  _P3_4
#define KB_C5_P3_3  _P3_3
#define KB_C6_P3_2  _P3_2
#define KB_C7_P3_1  _P3_1
#define KB_C8_P3_0  _P3_0
#define KB_C9_P2_5  _P2_5
#define KB_C10_P2_4 _P2_4
#define KB_C11_P2_3 _P2_3
#define KB_C12_P2_2 _P2_2
#define KB_C13_P2_1 _P2_1
#define KB_C14_P2_0 _P2_0
#define KB_C15_P1_5 _P1_5
#define KB_C16_P1_4 _P1_4

// Column Pins
#define KB_C0  P5_0
#define KB_C1  P5_1
#define KB_C2  P5_2
#define KB_C3  P3_5
#define KB_C4  P3_4
#define KB_C5  P3_3
#define KB_C6  P3_2
#define KB_C7  P3_1
#define KB_C8  P3_0
#define KB_C9  P2_5
#define KB_C10 P2_4
#define KB_C11 P2_3
#define KB_C12 P2_2
#define KB_C13 P2_1
#define KB_C14 P2_0
#define KB_C15 P1_5
#define KB_C16 P1_4

// LED PWM Registers
#define LED_PWM_C0  PWM40
#define LED_PWM_C1  PWM41
#define LED_PWM_C2  PWM42
#define LED_PWM_C3  PWM05
#define LED_PWM_C4  PWM04
#define LED_PWM_C5  PWM03
#define LED_PWM_C6  PWM02
#define LED_PWM_C7  PWM01
#define LED_PWM_C8  PWM00
#define LED_PWM_C9  PWM15
#define LED_PWM_C10 PWM14
#define LED_PWM_C11 PWM13
#define LED_PWM_C12 PWM12
#define LED_PWM_C13 PWM11
#define LED_PWM_C14 PWM10
#define LED_PWM_C15 PWM25
#define LED_PWM_C16 PWM24

// RGB Row Pins — mapeamento corrigido via diagnóstico hardware
//
// Mapeamento descoberto experimentalmente:
//   Fileira física 0 (F-keys):  R=P6_0,  G=???,   B=???
// Mapeamento CONFIRMADO experimentalmente (diagnose_rgb.py):
//   Fileira física 0 (F-keys):  R=P6_0,  G=P4_2(?), B=P4_1(?)
//   Fileira física 1 (Números): R=P6_1,  G=P0_4,   B=P0_3
//   Fileira física 2 (QWERTY):  R=P6_2,  G=P6_7,   B=P6_6
//   Fileira física 3 (ASDF):    R=P6_3,  G=P0_2,   B=P5_7
//   Fileira física 4 (ZXCV):    R=P6_4,  G=P4_5,   B=P4_6
//   Fileira física 5 (Espaço):  R=P6_5,  G=P4_3,   B=P4_4
//
// Padrão Port 6 para Vermelho: P6_0..P6_5 = linhas 0..5 (sequencial!)
// F-keys G/B: hipótese P4_2/P4_1 (pinos Port 4 ainda não testados)

// Row 0: F-keys — R=P6_0 (confirmado), G=P4_1 (confirmado), B=P4_0 (teste)
#define RGB_R0R P6_0
#define RGB_R0G P4_1
#define RGB_R0B P4_0

// Row 1: Números — todos confirmados
#define RGB_R1R P6_1
#define RGB_R1G P0_4
#define RGB_R1B P0_3

// Row 2: QWERTY — todos confirmados
#define RGB_R2R P6_2
#define RGB_R2G P6_7
#define RGB_R2B P6_6

// Row 3: ASDF — todos confirmados
#define RGB_R3R P6_3
#define RGB_R3G P0_2
#define RGB_R3B P5_7

// Row 4: ZXCV — R=P6_4 (sequencial Port6), G/B confirmados
#define RGB_R4R P6_4
#define RGB_R4G P4_5
#define RGB_R4B P4_6

// Row 5: Espaço — todos confirmados
#define RGB_R5R P6_5
#define RGB_R5G P4_3
#define RGB_R5B P4_4

// RGB Row Pin Bits
#define RGB_R0R_P6_0 _P6_0
#define RGB_R0G_P4_1 _P4_1
#define RGB_R0B_P4_0 _P4_0

#define RGB_R1R_P6_1 _P6_1
#define RGB_R1G_P0_4 _P0_4
#define RGB_R1B_P0_3 _P0_3

#define RGB_R2R_P6_2 _P6_2
#define RGB_R2G_P6_7 _P6_7
#define RGB_R2B_P6_6 _P6_6

#define RGB_R3R_P6_3 _P6_3
#define RGB_R3G_P0_2 _P0_2
#define RGB_R3B_P5_7 _P5_7

#define RGB_R4R_P6_4 _P6_4
#define RGB_R4G_P4_5 _P4_5
#define RGB_R4B_P4_6 _P4_6

#define RGB_R5R_P6_5 _P6_5
#define RGB_R5G_P4_3 _P4_3
#define RGB_R5B_P4_4 _P4_4

// Config Switch Pins
#define CONN_MODE_SWITCH P5_5 // 1 - USB, 0 - RF
#define OS_MODE_SWITCH   P5_6 // 1 - MAC, 0 - WIN

// Config Switch Pin Bits
#define CONN_MODE_SWITCH_P5_5 _P5_5 // 1 - USB, 0 - RF
#define OS_MODE_SWITCH_P5_6   _P5_6 // 1 - MAC, 0 - WIN

#define RF_BB_SPI_CS   P7_4
#define RF_BB_SPI_SCK  P4_7
#define RF_BB_SPI_MISO P0_6
#define RF_BB_SPI_MOSI P0_7
#define RF_BB_SPI_MOT  P0_5

#define RF_BB_SPI_CS_P7_4   _P7_4
#define RF_BB_SPI_SCK_P4_7  _P4_7
#define RF_BB_SPI_MISO_P0_6 _P0_6
#define RF_BB_SPI_MOSI_P0_7 _P0_7
#define RF_BB_SPI_MOT_P0_5  _P0_5

// Protocolo do aplicativo de configuracao (app.c): mapa de teclas, cores e macros
#define KB_APP_PROTOCOL 1
#define APP_MACRO_COUNT 16
#define BOOT_RESET_ROW  1 // Backspace
#define BOOT_RESET_COL  13
#define APP_REPORT_SIZE 32 // inclui o report id
#define LED_EFFECT_COUNT 5

enum custom_keycodes {
    LNK_24G = SAFE_RANGE,
    LNK_BT1,
    LNK_BT2,
    LNK_BT3,

    RGB_FX_NEXT,
    RGB_FX_PREV,
    RGB_BRI_UP,
    RGB_BRI_DN,
    RGB_SPD_UP,
    RGB_SPD_DN,
    UL_MODE,
    RESET_HOLD,
    FACT_RESET,

    // Novos codigos SEMPRE no fim: o aplicativo guarda estes numeros na flash.
    KB_LED_TOG,     // liga/desliga os LEDs
    KB_WIN_LOCK, // trava/destrava a tecla Windows
    KB_RESTART,  // reinicia o teclado
    APP_MACRO_0, // 16 macros seguidas
    APP_MACRO_LAST = APP_MACRO_0 + 15,

    KB_SAFE_RANGE,
};
