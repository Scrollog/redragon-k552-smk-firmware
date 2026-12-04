#pragma once

#include <stdint.h>

void    matrix_init();
uint8_t matrix_task();
void    matrix_scan_step();
uint8_t matrix_scan_count(void); // +1 por varredura completa (~4,5 ms)
uint8_t matrix_get_col(uint8_t col);

// Contador de fantasmas (so em DEBUG). Manda ao PC quantas vezes cada tecla das
// linhas 0-2 foi vista apertada e mexe em P7_4 (CS do radio): ligar so para investigar.
#define GHOST_DIAG 0

#if DEBUG == 1 && GHOST_DIAG == 1
void ghost_diag_task(void);
#endif
