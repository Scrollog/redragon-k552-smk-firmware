#include "kbdef.h"
#include "user_matrix.h"
#include "delay.h"

// Entre um passo e outro as colunas ficam em nivel baixo (post_scan) ou no PWM dos
// LEDs, entao a linha de uma tecla segurada comeca a leitura em nivel baixo. Com
// TODAS as colunas em alto, esperamos o pull-up devolver as 6 linhas ao alto antes
// de baixar a coluna que sera lida. Sem isso a tecla aparece em outras colunas.
#define ROW_RECOVERY_US 40

void user_matrix_pre_scan(uint8_t col)
{
    // set all columns to high
    P1 |= (uint8_t)(KB_C15_P1_5 | KB_C16_P1_4);
    P2 |= (uint8_t)(KB_C14_P2_0 | KB_C13_P2_1 | KB_C12_P2_2 | KB_C11_P2_3 | KB_C10_P2_4 | KB_C9_P2_5);
    P3 |= (uint8_t)(KB_C8_P3_0 | KB_C7_P3_1 | KB_C6_P3_2 | KB_C5_P3_3 | KB_C4_P3_4 | KB_C3_P3_5);
    P5 |= (uint8_t)(KB_C0_P5_0 | KB_C1_P5_1 | KB_C2_P5_2);

    delay_us(ROW_RECOVERY_US);

    // set current (!) column to low
    switch (col) {
        case 0:
            KB_C0 = 0;
            break;

        case 1:
            KB_C1 = 0;
            break;

        case 2:
            KB_C2 = 0;
            break;

        case 3:
            KB_C3 = 0;
            break;

        case 4:
            KB_C4 = 0;
            break;

        case 5:
            KB_C5 = 0;
            break;

        case 6:
            KB_C6 = 0;
            break;

        case 7:
            KB_C7 = 0;
            break;

        case 8:
            KB_C8 = 0;
            break;

        case 9:
            KB_C9 = 0;
            break;

        case 10:
            KB_C10 = 0;
            break;

        case 11:
            KB_C11 = 0;
            break;

        case 12:
            KB_C12 = 0;
            break;

        case 13:
            KB_C13 = 0;
            break;

        case 14:
            KB_C14 = 0;
            break;

        case 15:
            KB_C15 = 0;
            break;

        case 16:
            KB_C16 = 0;
            break;
    }
}

uint8_t user_matrix_scan_col(uint8_t col)
{
    (void)col;
    // grab key for the column state
    // P7_0 - R0 (F-keys)
    // P7_1 - R1 (Numbers)
    // P7_2 - R2 (QWERTY)
    // P7_3 - R3 (ASDF)
    // P5_3 - R4 (ZXCV)
    // P5_4 - R5 (Spacebar)
    // 
    // Bits 6 and 7 are unused and set to 1
    return (P7 & 0x0F) | ((P5 & 0x18) << 1) | 0xC0;
}

void user_matrix_post_scan()
{
    // set all columns down to low
    P1 &= (uint8_t)~(KB_C15_P1_5 | KB_C16_P1_4);
    P2 &= (uint8_t)~(KB_C14_P2_0 | KB_C13_P2_1 | KB_C12_P2_2 | KB_C11_P2_3 | KB_C10_P2_4 | KB_C9_P2_5);
    P3 &= (uint8_t)~(KB_C8_P3_0 | KB_C7_P3_1 | KB_C6_P3_2 | KB_C5_P3_3 | KB_C4_P3_4 | KB_C3_P3_5);
    P5 &= (uint8_t)~(KB_C0_P5_0 | KB_C1_P5_1 | KB_C2_P5_2);
}
