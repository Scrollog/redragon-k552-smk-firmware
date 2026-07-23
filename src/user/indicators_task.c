#include "indicators.h"

// Default no-op. Keyboards that need to do heavy per-frame work (e.g. unpacking
// a host RGB frame) outside of the PWM/scan interrupt override this in their own
// layout indicators.c and have it called from the main loop.
void indicators_task() {}
