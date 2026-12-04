#pragma once

#include "sh68f90a.h"
#include "report.h"
#include <stdint.h>

enum {
    USB_PROTOCOL_BOOT   = 0,
    USB_PROTOCOL_REPORT = 1,
};

extern volatile uint8_t __xdata usb_reset_count;
extern volatile uint8_t __xdata usb_suspended;

void    usb_init();
void    usb_send_report(__xdata report_keyboard_t *report);
void    usb_send_nkro(__xdata report_nkro_t *report);
void    usb_send_extra(__xdata report_extra_t *report);
void    usb_send_app(__xdata uint8_t *report);
uint8_t usb_device_state_get_protocol();

#if DEBUG == 1
bool usb_is_configured();
#endif // DEBUG

void usb_interrupt_handler() __interrupt(_INT_USB);
