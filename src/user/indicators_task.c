#include "indicators.h"

// Default no-op. Keyboards that need heavy per-frame work (e.g. unpacking a host
// RGB frame) override this in their own layout indicators.c and run it from the
// main loop, keeping that work out of the PWM/scan interrupt.
void indicators_task() {}
