#pragma once

#include <stdint.h>
#include <stdbool.h>

// Persistence of records (up to 506 bytes each) in reserved on-chip flash sectors, via
// the SH68F90A Sector Self-Programming (SSP) feature. Survives power cycles, but a
// firmware reflash wipes it. See flash.c for the storage layout & safety.

#define FLASH_ADDR_SETTINGS 0xEC00u
#define FLASH_ADDR_KEYMAP   0xEA00u
#define FLASH_ADDR_COLORS   0xE800u
#define FLASH_ADDR_MACROS   0xE600u
#define FLASH_ADDR_KEYMAP2  0xE400u // layers 2 and 3 (one record cannot hold 4 layers)
#define FLASH_ADDR_NUMBER   0xE200u // lowest record: also the --code-size cap

// Arguments of the functions below (globals in __xdata: internal RAM is full).
// Main loop only.
extern __xdata uint16_t         flash_addr;
extern __xdata uint8_t *__xdata flash_ptr;
extern __xdata uint16_t         flash_len;

// Copies the stored record into flash_ptr and returns true iff a valid record of exactly
// flash_len bytes exists; otherwise leaves flash_ptr untouched and returns false.
bool flash_record_load(void);

// One stored byte (the caller knows that the record is valid).
uint8_t flash_record_byte(uint16_t i);

// Erase + rewrite the record (no-op if the stored bytes already match). Briefly
// disables interrupts while each flash operation runs.
void flash_record_save(void);

// Erases the record, so the next load fails and defaults are used.
void flash_record_erase(void);
