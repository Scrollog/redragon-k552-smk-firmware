#include "settings.h"
#include "flash.h"

#include <stdbool.h>

#define SETTINGS_SAVE_TICKS 450 // ~2 s

__xdata user_settings_t user_settings;

// What flash holds, or will hold after the pending write.
static __xdata user_settings_t settings_saved;

static __xdata bool     settings_pending;
static __xdata uint16_t settings_wait;
static __xdata uint8_t  settings_tick;

void settings_load(void)
{
    flash_addr = FLASH_ADDR_SETTINGS;
    flash_ptr  = (__xdata uint8_t *)&user_settings;
    flash_len  = sizeof(user_settings);
    flash_record_load();
    settings_mark_saved();
}

static void settings_write(void)
{
    settings_pending = false;
    flash_addr       = FLASH_ADDR_SETTINGS;
    flash_ptr        = (__xdata uint8_t *)&settings_saved;
    flash_len        = sizeof(settings_saved);
    flash_record_save();
}

void settings_mark_saved(void)
{
    __xdata uint8_t i;

    settings_pending = false;
    for (i = 0; i < sizeof(user_settings); i++) {
        ((__xdata uint8_t *)&settings_saved)[i] = ((__xdata uint8_t *)&user_settings)[i];
    }
}

bool settings_is_saved(void)
{
    __xdata uint8_t i;

    for (i = 0; i < sizeof(user_settings); i++) {
        if (((__xdata uint8_t *)&settings_saved)[i] != ((__xdata uint8_t *)&user_settings)[i]) {
            return false;
        }
    }
    return true;
}

void settings_save(void)
{
    settings_mark_saved();
    settings_write();
}

void settings_touch(uint16_t fields)
{
    __xdata uint8_t i;

    for (i = 0; i < sizeof(user_settings); i++) {
        if (fields & 1) {
            ((__xdata uint8_t *)&settings_saved)[i] = ((__xdata uint8_t *)&user_settings)[i];
        }
        fields >>= 1;
    }
    settings_pending = true;
    settings_wait    = SETTINGS_SAVE_TICKS;
}

void settings_task(uint8_t tick)
{
    __xdata uint8_t step = (uint8_t)(tick - settings_tick);

    settings_tick = tick;
    if (!settings_pending) {
        return;
    }
    if (settings_wait > step) {
        settings_wait -= step;
        return;
    }
    settings_write();
}

void settings_flush(void)
{
    if (settings_pending) {
        settings_write();
    }
}
