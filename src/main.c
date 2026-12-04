#include "clock.h"
#include "ldo.h"
#include "watchdog.h"
#include "delay.h"
#include "isp.h"
#include "uart.h"
#include "usb.h"
#include "debug.h"
#include "matrix.h"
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

    // Prioridades de interrupcao (IEN1/IPH1/IPL1: bit0=USB, bit1=PWM0, bit6=UART).
    // Prioridade = (IPH<<1)|IPL, 0=menor..3=maior.
    //
    // A PWM0 dispara o refresh multiplexado dos LEDs (e o scan da matriz). Ela
    // PRECISA ter prioridade maior que a USB; caso contrario o tráfego USB (ex.:
    // ~2300 pacotes/s do SignalRGB no EP0) atrasa a ISR do PWM em momentos
    // variaveis e o brilho dos LEDs fica instavel/piscando.

    // PWM0 (bit1) -> prioridade 3 (maxima)
    IPH1 |= (1 << 1);
    IPL1 |= (1 << 1);

    // USB (bit0) -> prioridade 2
    IPH1 |= (1 << 0);
    IPL1 &= ~(1 << 0);

#if DEBUG == 1
    // UART (bit6) -> prioridade 1 (console de debug, abaixo da USB)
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

        // desempacota frames RGB do host fora da ISR do scan/refresh (evita
        // flicker causado por uma interrupcao longa demais a cada frame)
        indicators_task();

#if DEBUG == 1
#    if GHOST_DIAG == 1
        ghost_diag_task();
#    endif
        stack_task();
        console_task();
#endif
    }
}
