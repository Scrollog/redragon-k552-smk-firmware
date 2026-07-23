#include "clock.h"
#include "ldo.h"
#include "watchdog.h"
#include "delay.h"
#include "isp.h"
#include "uart.h"
#include "usb.h"
#include "debug.h"
#include "matrix.h"
#include "report.h"
#include "utils.h"
#include "keyboard.h"
#include "user_init.h"
#include "indicators.h"
#include "uart.h"
#include "kb.h"
#include "console.h"
#include "stack.h"
#ifdef RF_ENABLED
#    include "rf_controller.h"
#endif

#include "pwm.h" // TODO: interrupt is defined here and need to be imported in main, centralise interupt definitions

#include <stdio.h>

void init()
{
    ldo_init();
    clock_init();
#if DEBUG == 1
    uart_init();
#endif

    user_init();

    matrix_init();
    keyboard_init();
    usb_init();

    // Interrupt priorities (IEN1/IPH1/IPL1 bit layout: bit0=USB, bit1=PWM0, bit6=UART).
    // Priority value = (IPH<<1)|IPL, 0=lowest..3=highest.
    //
    // PWM0 drives the matrix scan AND the LED refresh (pwm_interrupt_handler ->
    // matrix_scan_step). It MUST outrank USB, otherwise a flood of RGB frames from
    // the host (e.g. SignalRGB) monopolises the USB ISR and starves the scan,
    // freezing input and the LED effect for seconds at a time.

    // PWM0 (bit1) -> priority 3 (highest)
    IPH1 |= (1 << 1);
    IPL1 |= (1 << 1);

    // USB (bit0) -> priority 2
    IPH1 |= (1 << 0);
    IPL1 &= ~(1 << 0);

#if DEBUG == 1
    // UART (bit6) -> priority 1 (debug console, keep below USB)
    IPH1 &= ~(1 << 6);
    IPL1 |= (1 << 6);
#endif

    EA = 1; // enable interrupts
}

void main()
{
#if DEBUG == 1
    stack_paint(); // must run before interrupts/deep calls to capture true peak
#endif

    init();

    dprintf("SMK v" TOSTRING(SMK_VERSION) "\r\n");
    dprintf("DEVICE vId:" TOSTRING(USB_VID) " pId:" TOSTRING(USB_PID) "\n\r");

    delay_ms(1000);

    kb_init();

#ifdef RF_ENABLED
    rf_init();
#endif

    // enable pwm and interrupt (driving matrix scan)
    indicators_start();

    delay_ms(1000);

    while (1) {
        CLR_WDT();

        kb_update_switches();

        kb_update();

        matrix_task();

        // reenvia o report do teclado se ficou pendente (endpoint IN estava
        // ocupado no momento do evento) assim que o endpoint liberar
        report_task();

        // desempacota frames RGB do host fora da ISR do scan da matriz
        indicators_task();

#if DEBUG == 1
        stack_task();
        console_task();
#endif
    }
}
