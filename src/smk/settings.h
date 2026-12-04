#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Persistent user settings, stored as one blob in flash (see settings.c / flash.h).
//
// To save more things across power cycles, add fields to this struct. Keep it small
// (it shares one 512-byte flash sector) and note that a firmware reflash resets it to
// the defaults set by the caller before settings_load().
typedef struct {
    // main backlight (key matrix rows)
    uint8_t led_effect;     // selected backlight effect (or "off")
    uint8_t led_brightness; // 0 (dark) .. 255 (full)
    uint8_t led_speed;      // phase increment per regen sweep (1 = slowest)
    // user / underglow lights (independent of main)
    uint8_t ul_effect;
    uint8_t ul_brightness;
    uint8_t ul_speed;
    uint8_t led_power; // 1 = LEDs on
    uint8_t led_r;     // color of the solid effect
    uint8_t led_g;
    uint8_t led_b;
} user_settings_t;

extern __xdata user_settings_t user_settings;

// Overwrites `user_settings` with the persisted values if a valid record exists;
// otherwise leaves it untouched. Set defaults into `user_settings` before calling.
void settings_load(void);

// Persists the current `user_settings` (no-op if it already matches what's stored).
void settings_save(void);

// Marks some fields as changed (bit n = byte n of the struct): only those are stored, so
// values that are just being tested are not saved with them. settings_task() writes only
// after a few seconds without new changes, so the flash is not worn on every key press.
#define SETTINGS_FIELD(f) ((uint16_t)1 << offsetof(user_settings_t, f))
#define SETTINGS_ALL      0xFFFFu
void settings_touch(uint16_t fields);
void settings_task(uint8_t tick); // tick: scan counter (~4.5 ms)
void settings_flush(void);        // saves now if there is a pending change

// Considers the current values as the stored ones, without writing them.
void settings_mark_saved(void);

// True iff the current values are the stored ones (or about to be, by settings_task()).
bool settings_is_saved(void);
