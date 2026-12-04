#pragma once

#include <stdint.h>

void    matrix_init();
uint8_t matrix_task();
void    matrix_scan_step();
uint8_t matrix_scan_count(void); // +1 per full scan (~4.5 ms)
uint8_t matrix_get_col(uint8_t col);

// Ghost counter (DEBUG only). Sends the PC how many times each key of rows 0-2
// was seen pressed and drives P7_4 (radio CS): enable only to investigate.
#define GHOST_DIAG 0

#if DEBUG == 1 && GHOST_DIAG == 1
void ghost_diag_task(void);
#endif
