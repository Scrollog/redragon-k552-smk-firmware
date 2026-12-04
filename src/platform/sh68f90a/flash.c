#include "flash.h"
#include "sh68f90a.h"
#include <stdbool.h>

// On-chip flash is 128 x 512-byte sectors (64K). The bootloader occupies the top 4K
// (0xF000-0xFFFF), and the flasher stores the app's reset-vector redirect at 0xEFFC
// (sector 119) which the bootloader uses to enter the app - so sector 119 must NEVER
// be erased. We use the sectors just below it, and cap the linker (--code-size, see
// flash.h) so no program code is ever placed there.
//
// Each record owns one 512-byte sector (addresses in flash.h); the linker cap keeps
// program code below the lowest one.
#define REC_MAGIC0 0x5Au
#define REC_MAGIC1 0xA6u // 0xA5 was the old 8-bit-length settings record
// record layout: [magic0][magic1][len lo][len hi][payload x len][sum lo][sum hi]
#define REC_HDR 4u

__xdata uint16_t         flash_addr;
__xdata uint8_t *__xdata flash_ptr;
__xdata uint16_t         flash_len;

// SSP operation codes and the fixed unlock sequence (datasheet 7.4).
#define SSP_PROGRAM 0x6Eu
#define SSP_ERASE   0xE6u

static uint8_t flash_read(uint16_t addr)
{
    const __code uint8_t *p = (const __code uint8_t *)addr;
    return *p;
}

// SSP unlock + trigger. IB_CON2..5 must be written 0x05,0x0A,0x09,0x06 in order with
// no intervening writes; the 4 NOPs cover the auto-IDLE while the flash op runs.
static void ssp_run(uint16_t addr, uint8_t op, uint8_t data)
{
    EA        = 0;
    XPAGE     = (uint8_t)(addr >> 8);
    IB_OFFSET = (uint8_t)(addr & 0xFFu);
    IB_DATA   = data;
    IB_CON1   = op;
    IB_CON2   = 0x05;
    IB_CON3   = 0x0A;
    IB_CON4   = 0x09;
    IB_CON5   = 0x06;
    // clang-format off
    __asm
        nop
        nop
        nop
        nop
    __endasm;
    // clang-format on
    XPAGE = 0;
    EA    = 1;
}

static void flash_program(uint16_t addr, uint8_t data)
{
    ssp_run(addr, SSP_PROGRAM, data);
}

static bool flash_record_header_ok(void)
{
    if (flash_read(flash_addr) != REC_MAGIC0 || flash_read(flash_addr + 1) != REC_MAGIC1) {
        return false;
    }
    return flash_read(flash_addr + 2) == (uint8_t)(flash_len & 0xff) && flash_read(flash_addr + 3) == (uint8_t)(flash_len >> 8);
}

static bool flash_record_valid(void)
{
    __xdata uint16_t i;
    __xdata uint16_t sum = 0;

    if (!flash_record_header_ok()) {
        return false; // empty, or a different-sized record (e.g. struct changed)
    }
    for (i = 0; i < flash_len; i++) {
        sum += flash_read(flash_addr + REC_HDR + i);
    }
    if (flash_read(flash_addr + REC_HDR + flash_len) != (uint8_t)(sum & 0xff)) {
        return false;
    }
    return flash_read(flash_addr + REC_HDR + flash_len + 1) == (uint8_t)(sum >> 8);
}

uint8_t flash_record_byte(uint16_t i)
{
    return flash_read(flash_addr + REC_HDR + i);
}

static bool flash_record_same(void)
{
    __xdata uint16_t i;

    if (!flash_record_valid()) {
        return false;
    }
    for (i = 0; i < flash_len; i++) {
        if (flash_read(flash_addr + REC_HDR + i) != flash_ptr[i]) {
            return false;
        }
    }
    return true;
}

bool flash_record_load(void)
{
    __xdata uint16_t i;

    if (!flash_record_valid()) {
        return false;
    }

    // valid: commit only now, so a bad record never corrupts the caller's data
    for (i = 0; i < flash_len; i++) {
        flash_ptr[i] = flash_read(flash_addr + REC_HDR + i);
    }
    return true;
}

void flash_record_erase(void)
{
    if (flash_read(flash_addr) != 0xFF || flash_read(flash_addr + 1) != 0xFF) {
        ssp_run(flash_addr, SSP_ERASE, 0);
    }
}

void flash_record_save(void)
{
    __xdata uint16_t i;
    __xdata uint16_t sum = 0;

    if (flash_record_same()) {
        return; // avoids wear
    }
    for (i = 0; i < flash_len; i++) {
        sum += flash_ptr[i];
    }

    // The SH68F90A only programs bytes right after a sector erase, so each change
    // rewrites the whole record. The magic goes last: a power cut in the middle
    // leaves an invalid record (defaults) instead of a half-written one.
    ssp_run(flash_addr, SSP_ERASE, 0);
    flash_program(flash_addr + 2, (uint8_t)(flash_len & 0xff));
    flash_program(flash_addr + 3, (uint8_t)(flash_len >> 8));
    for (i = 0; i < flash_len; i++) {
        flash_program(flash_addr + REC_HDR + i, flash_ptr[i]);
    }
    flash_program(flash_addr + REC_HDR + flash_len, (uint8_t)(sum & 0xff));
    flash_program(flash_addr + REC_HDR + flash_len + 1, (uint8_t)(sum >> 8));
    flash_program(flash_addr + 0, REC_MAGIC0);
    flash_program(flash_addr + 1, REC_MAGIC1);
}
