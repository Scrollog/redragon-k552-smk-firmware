#include "settings.h"
#include "flash.h"

#include <stdbool.h>

#define SETTINGS_SAVE_TICKS 450 // ~2 s

__xdata user_settings_t user_settings;

static __xdata bool     settings_pending;
static __xdata uint16_t settings_wait;
static __xdata uint8_t  settings_tick;

void settings_load(void)
{
    settings_pending = false;
    flash_addr       = FLASH_ADDR_SETTINGS;
    flash_ptr        = (__xdata uint8_t *)&user_settings;
    flash_len        = sizeof(user_settings);
    flash_record_load();
}

void settings_save(void)
{
    settings_pending = false;
    flash_addr       = FLASH_ADDR_SETTINGS;
    flash_ptr        = (__xdata uint8_t *)&user_settings;
    flash_len        = sizeof(user_settings);
    flash_record_save();
}

void settings_touch(void)
{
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
    settings_save();
}

void settings_flush(void)
{
    if (settings_pending) {
        settings_save();
    }
}
