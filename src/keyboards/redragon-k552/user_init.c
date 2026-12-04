#include "kbdef.h"
#include "user_init.h"
#include "pwm.h"

// TODO: move these defines out
#define PWM_PERD 0x0400 // 1024 / PWM_CLK ~= 43 us

#define PWM_DUTY1 (uint16_t)PWM_PERD
#define PWM_DUTY2 (uint16_t)0

#define PWM_PERDH_INIT ((uint8_t)(PWM_PERD >> 8))
#define PWM_PERDL_INIT ((uint8_t)(PWM_PERD))

void user_gpio_init();
void user_pwm_init();

void user_init()
{
    user_gpio_init();
    user_pwm_init();

    IEN1 |= (1 << 1); // EPWM0
}

void user_gpio_init()
{
    // configure driving capabilities
    DRVCON = 0x05; // allow P1 to be changed
    P1DRV  = 0x00; // 25mA

    DRVCON = 0x45; // allow P2 to be changed
    P2DRV  = 0x00; // 25mA

    DRVCON = 0x85; // allow P3 to be changed
    P3DRV  = 0x00; // 25mA

    DRVCON = 0xc5; // allow P5 to be changed
    P5DRV  = 0x00; // 25mA

    DRVCON = 0;

    // Port 0: R1G(P0_4), R1B(P0_3), R3G(P0_2) — P0_0/P0_1 reservados para USB
    P0CR = (uint8_t)(RGB_R3G_P0_2 | RGB_R1B_P0_3 | RGB_R1G_P0_4);
    // Port 1: KB_C15 (P1_5) e KB_C16 (P1_4)
    P1CR = (uint8_t)(KB_C15_P1_5 | KB_C16_P1_4);
    P2CR = (uint8_t)(KB_C14_P2_0 | KB_C13_P2_1 | KB_C12_P2_2 | KB_C11_P2_3 | KB_C10_P2_4 | KB_C9_P2_5);
    P3CR = (uint8_t)(KB_C8_P3_0 | KB_C7_P3_1 | KB_C6_P3_2 | KB_C5_P3_3 | KB_C4_P3_4 | KB_C3_P3_5);
    // Port 4: R0B(P4_0), R0G(P4_1), R5G(P4_3), R5B(P4_4), R4G(P4_5), R4B(P4_6)
    P4CR = (uint8_t)(RGB_R0B_P4_0 | RGB_R0G_P4_1 | RGB_R5G_P4_3 | RGB_R5B_P4_4 | RGB_R4G_P4_5 | RGB_R4B_P4_6);
    // Port 5: colunas C0-C2, R3B(P5_7)
    P5CR = (uint8_t)(KB_C0_P5_0 | KB_C1_P5_1 | KB_C2_P5_2 | RGB_R3B_P5_7);
    // Port 6: R0R(P6_0) R1R(P6_1) R2R(P6_2) R3R(P6_3) R4R(P6_4) R5R(P6_5) R2B(P6_6) R2G(P6_7)
    P6CR = (uint8_t)(RGB_R0R_P6_0 | RGB_R1R_P6_1 | RGB_R2R_P6_2 | RGB_R3R_P6_3 | RGB_R4R_P6_4 | RGB_R5R_P6_5 | RGB_R2B_P6_6 | RGB_R2G_P6_7);

    P5PCR = (uint8_t)(KB_R4_P5_3 | KB_R5_P5_4 | CONN_MODE_SWITCH_P5_5 | OS_MODE_SWITCH_P5_6);
    P7PCR = (uint8_t)(KB_R0_P7_0 | KB_R1_P7_1 | KB_R2_P7_2 | KB_R3_P7_3);

    if (DEBUG) {
        // UART TXD conflicts with CONN_MODE_SWITCH
        // FIXME: make this configurable somehow
        // P5CR |= CONN_MODE_SWITCH_P5_5;
        // P5PCR &= ~CONN_MODE_SWITCH_P5_5;
    }

    // BB SPI pins for RF
    P7 |= RF_BB_SPI_CS_P7_4;
    P4 |= RF_BB_SPI_SCK_P4_7;
    P0 |= (RF_BB_SPI_MOSI_P0_7 | RF_BB_SPI_MOT_P0_5);

    P7CR |= RF_BB_SPI_CS_P7_4;
    P4CR |= RF_BB_SPI_SCK_P4_7;
    P0CR |= (RF_BB_SPI_MOSI_P0_7 | RF_BB_SPI_MOT_P0_5);

    P0PCR |= RF_BB_SPI_MISO_P0_6;
}

void user_pwm_init()
{
    PWM0PERDH = PWM_PERDH_INIT;
    PWM0PERDL = PWM_PERDL_INIT;

    PWM1PERDH = PWM_PERDH_INIT;
    PWM1PERDL = PWM_PERDL_INIT;

    PWM2PERDH = PWM_PERDH_INIT;
    PWM2PERDL = PWM_PERDL_INIT;

    PWM4PERDH = PWM_PERDH_INIT;
    PWM4PERDL = PWM_PERDL_INIT;

    SET_PWM_DUTY(LED_PWM_C0, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C1, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C2, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C3, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C4, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C5, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C6, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C7, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C8, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C9, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C10, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C11, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C12, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C13, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C14, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C15, PWM_DUTY1, PWM_DUTY2);
    SET_PWM_DUTY(LED_PWM_C16, PWM_DUTY1, PWM_DUTY2);
}
