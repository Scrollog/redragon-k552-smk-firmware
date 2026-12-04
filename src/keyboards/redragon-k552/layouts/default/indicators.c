#include "indicators.h"
#include "kbdef.h"
#include "pwm.h"
#include "settings.h"
#include "app.h"
#include <string.h>
#ifdef RF_ENABLED
#    include "rf_controller.h"
#endif

// TODO: move these defines out
#define PWM_CLK_DIV         0b010 // PWM_CLK = SYS_CLK / 4
#define PWM_SS_BIT          (1 << 3)
#define PWM_MOD_BIT         (1 << 4)
#define PWM_INT_ENABLE_BIT  (1 << 6)
#define PWM_MODE_ENABLE_BIT (1 << 7)

// TESTE A/B: com 1, o refresh de LED nao aciona nenhum sink/coluna (LEDs apagados).
// Resultado: fantasmas PERSISTEM com LED off -> nao e o drive de LED. Religado.
#define LED_DRIVE_DISABLE 0

#define LED_ROWS MATRIX_ROWS
#define LED_COLS MATRIX_COLS

#define LED_UL_ROW    LED_ROWS
#define LED_SCAN_ROWS (LED_ROWS)

#define LED_SPEED_DEFAULT    4
#define LED_UL_SPEED_DEFAULT 1
#define LED_SPEED_MIN        1
#define LED_SPEED_MAX        16

#define UL_STATUS_COLS (LED_COLS / 2)

#define LED_BRIGHTNESS_DEFAULT 255
#define LED_BRIGHTNESS_STEP    32
#define LED_BRIGHTNESS_MIN     31 // Fn+espaco apaga; a seta nunca chega ao escuro total

#define LED_DUTY(v) (uint16_t)(0x0400u - ((uint16_t)(v) << 2))

#define SCALE_BRI(v)    (uint8_t)(((uint16_t)(uint8_t)(v) * user_settings.led_brightness) >> 8)
#define SCALE_UL_BRI(v) (uint8_t)(((uint16_t)(uint8_t)(v) * user_settings.ul_brightness) >> 8)

typedef enum {
    FX_RADIAL = 0,
    FX_HORIZONTAL,
    FX_VERTICAL,
    FX_SOLID,
    FX_CUSTOM, // uma cor por tecla (app_colors)
    FX_COUNT
} led_effect_t;

#define FX_OFF FX_COUNT
_Static_assert(FX_COUNT == LED_EFFECT_COUNT, "LED_EFFECT_COUNT (kbdef.h) deve acompanhar led_effect_t");

#include LED_GEOMETRY_HEADER
_Static_assert(LED_GEOMETRY_ROWS == LED_ROWS && LED_GEOMETRY_COLS == LED_COLS, "generated LED geometry size does not match the key matrix");

static __xdata uint8_t led_fb[LED_ROWS][3][LED_COLS];
static __xdata uint8_t led_ul_fb[3][LED_COLS];

static __xdata uint8_t led_row;
static __xdata uint8_t led_color;

static __xdata uint8_t led_phase;
static __xdata uint8_t ul_phase;
static __xdata uint8_t regen_row;
static __xdata uint8_t regen_col;

// Contador de passos da animacao: a ISR so incrementa regen_tick; o loop principal
// so escreve regen_done. Cada variavel tem um unico escritor, sem corrida.
static volatile __xdata uint8_t regen_tick;
static __xdata uint8_t          regen_done;

// limite por chamada, para nao atrasar a leitura das teclas no loop principal
#define REGEN_MAX_PER_TASK 4

#include "report.h"

__xdata uint8_t rgb_rx_buf[RGB_REPORT_SIZE];
volatile uint8_t host_rgb_pending = 0;
__xdata volatile uint8_t host_rgb_active = 0;
static __xdata uint16_t boot_ignore_rgb; // ~18 s immunity at boot (counts full scans)

// Sem quadros do PC por ~5 s, o teclado volta ao efeito proprio. host_idle conta blocos
// de 16 varreduras (~72 ms): a ISR soma, o loop principal zera (um byte cada).
#define HOST_IDLE_LIMIT 70
static volatile __xdata uint8_t host_idle;
static __xdata uint8_t          host_idle_div;

void        indicators_pwm_enable();
void        indicators_pwm_disable();
static void led_regen_one();
static void led_enable_sink();
static void led_set_columns();

void settings_defaults(void)
{
    user_settings.led_effect     = FX_RADIAL;
    user_settings.led_brightness = LED_BRIGHTNESS_DEFAULT;
    user_settings.led_speed      = LED_SPEED_DEFAULT;
    user_settings.ul_effect      = FX_RADIAL;
    user_settings.ul_brightness  = LED_BRIGHTNESS_DEFAULT;
    user_settings.ul_speed       = LED_UL_SPEED_DEFAULT;
    user_settings.led_power      = 1;
    user_settings.led_r          = 255;
    user_settings.led_g          = 255;
    user_settings.led_b          = 255;
}

// Corrige valores fora da faixa (flash antiga ou aplicativo).
void settings_clamp(void)
{
    if (user_settings.led_effect >= FX_COUNT) {
        user_settings.led_effect = FX_RADIAL;
    }
    if (user_settings.led_speed < LED_SPEED_MIN) {
        user_settings.led_speed = LED_SPEED_MIN;
    }
    if (user_settings.led_speed > LED_SPEED_MAX) {
        user_settings.led_speed = LED_SPEED_MAX;
    }
    if (user_settings.ul_effect > FX_OFF) {
        user_settings.ul_effect = FX_OFF;
    }
    if (user_settings.ul_speed < LED_SPEED_MIN) {
        user_settings.ul_speed = LED_SPEED_MIN;
    }
    if (user_settings.ul_speed > LED_SPEED_MAX) {
        user_settings.ul_speed = LED_SPEED_MAX;
    }
    if (user_settings.led_power > 1) {
        user_settings.led_power = 1;
    }
}

void indicators_factory_reset()
{
    settings_defaults();
    settings_touch();
}

void indicators_start()
{
    led_row   = 0;
    led_color = 0;

    led_phase = 0;
    ul_phase  = 0;
    regen_row = 0;
    regen_col = 0;
    regen_tick = 0;
    regen_done = 0;

    // EXPLICITLY INITIALIZE XRAM VARIABLES
    host_rgb_pending = 0;
    host_rgb_active  = 0;
    boot_ignore_rgb  = 4000;

    host_idle        = 0;
    host_idle_div    = 0;

    settings_defaults();
    settings_load();
    settings_clamp();

    indicators_pwm_enable();
}

// Fn+espaco
void indicators_toggle()
{
    user_settings.led_power = !user_settings.led_power;
    settings_touch();
}

void indicators_next_effect()
{
    if (++user_settings.led_effect >= FX_COUNT) {
        user_settings.led_effect = 0;
    }
    user_settings.led_power = 1;
    settings_touch();
}

void indicators_prev_effect()
{
    if (user_settings.led_effect == 0) {
        user_settings.led_effect = FX_COUNT - 1;
    } else {
        user_settings.led_effect--;
    }
    user_settings.led_power = 1;
    settings_touch();
}

void indicators_brightness_up()
{
    if (user_settings.led_brightness > (uint8_t)(255 - LED_BRIGHTNESS_STEP)) {
        user_settings.led_brightness = 255;
    } else {
        user_settings.led_brightness = (uint8_t)(user_settings.led_brightness + LED_BRIGHTNESS_STEP);
    }
    settings_touch();
}

void indicators_brightness_down()
{
    if (user_settings.led_brightness < LED_BRIGHTNESS_STEP + LED_BRIGHTNESS_MIN) {
        user_settings.led_brightness = LED_BRIGHTNESS_MIN;
    } else {
        user_settings.led_brightness = (uint8_t)(user_settings.led_brightness - LED_BRIGHTNESS_STEP);
    }
    settings_touch();
}

void indicators_speed_up()
{
    if (user_settings.led_speed < LED_SPEED_MAX) {
        user_settings.led_speed++;
    }
    settings_touch();
}

void indicators_speed_down()
{
    if (user_settings.led_speed > LED_SPEED_MIN) {
        user_settings.led_speed--;
    }
    settings_touch();
}

void indicators_ul_next_effect()
{
    if (++user_settings.ul_effect > FX_OFF) {
        user_settings.ul_effect = 0;
    }
    settings_touch();
}

void indicators_ul_prev_effect()
{
    if (user_settings.ul_effect == 0) {
        user_settings.ul_effect = FX_OFF;
    } else {
        user_settings.ul_effect--;
    }
    settings_touch();
}

void indicators_ul_brightness_up()
{
    if (user_settings.ul_brightness > (uint8_t)(255 - LED_BRIGHTNESS_STEP)) {
        user_settings.ul_brightness = 255;
    } else {
        user_settings.ul_brightness = (uint8_t)(user_settings.ul_brightness + LED_BRIGHTNESS_STEP);
    }
    settings_touch();
}

void indicators_ul_brightness_down()
{
    if (user_settings.ul_brightness < LED_BRIGHTNESS_STEP) {
        user_settings.ul_brightness = 0;
    } else {
        user_settings.ul_brightness = (uint8_t)(user_settings.ul_brightness - LED_BRIGHTNESS_STEP);
    }
    settings_touch();
}

void indicators_ul_speed_up()
{
    if (user_settings.ul_speed < LED_SPEED_MAX) {
        user_settings.ul_speed++;
    }
    settings_touch();
}

void indicators_ul_speed_down()
{
    if (user_settings.ul_speed > LED_SPEED_MIN) {
        user_settings.ul_speed--;
    }
    settings_touch();
}

void indicators_pre_update()
{
    // set all rgb sinks to low (animation step will enable needed ones)
    // P0: R3G(P0_2), R1B(P0_3), R1G(P0_4)
    P0 &= ~(RGB_R3G_P0_2 | RGB_R1B_P0_3 | RGB_R1G_P0_4);
    // P4: R0B(P4_0), R0G(P4_1), R5G(P4_3), R5B(P4_4), R4G(P4_5), R4B(P4_6)
    P4 &= ~(RGB_R0B_P4_0 | RGB_R0G_P4_1 | RGB_R5G_P4_3 | RGB_R5B_P4_4 | RGB_R4G_P4_5 | RGB_R4B_P4_6);
    // P5: R3B(P5_7)
    P5 &= ~(RGB_R3B_P5_7);
    // P6: todos os reds P6_0..P6_5 + P6_6(R2B) + P6_7(R2G)
    P6 &= ~(RGB_R0R_P6_0 | RGB_R1R_P6_1 | RGB_R2R_P6_2 | RGB_R3R_P6_3 | RGB_R4R_P6_4 | RGB_R5R_P6_5 | RGB_R2B_P6_6 | RGB_R2G_P6_7);

    indicators_pwm_disable();
}

// Desempacota o frame RGB recebido do host (SignalRGB) do buffer de recepcao
// para o framebuffer. E uma operacao pesada (102 iteracoes em __xdata) e roda no
// LOOP PRINCIPAL, NAO na interrupcao do PWM. Se rodasse na ISR (como antes), a
// cada frame (~60x/s) uma execucao da interrupcao ficava longa demais, atrasando
// o refresh dos LEDs naquele instante -> flicker que varre as fileiras.
//
// Fica em funcao separada (folha) de proposito: assim as temporarias continuam na
// area de overlay e nao gastam RAM interna, que esta no limite.
static void led_unpack_host_frame()
{
    __xdata uint8_t *src;
    __xdata uint8_t r;
    __xdata uint8_t c;
    __xdata uint16_t offset;

    if (!host_rgb_pending) {
        return;
    }

    if (boot_ignore_rgb == 0) {
        offset = 0;
        src    = rgb_rx_buf;

        for (r = 0; r < LED_ROWS; r++) {
            for (c = 0; c < LED_COLS; c++) {
                led_fb[r][1][c] = SCALE_BRI(src[offset + c]);                  // Green
                led_fb[r][0][c] = SCALE_BRI(src[offset + LED_COLS + c]);       // Red
                led_fb[r][2][c] = SCALE_BRI(src[offset + (LED_COLS * 2) + c]); // Blue
            }
            offset += (LED_COLS * 3);
        }
        host_rgb_active = 1;
        host_idle       = 0;
    }
    host_rgb_pending = 0;
}

void indicators_task()
{
    uint8_t budget = REGEN_MAX_PER_TASK;

    led_unpack_host_frame();
    if (host_rgb_active && host_idle >= HOST_IDLE_LIMIT) {
        host_rgb_active = 0; // o PC parou de mandar cores
    }

    // O calculo de cor usa __mulint, que guarda parametros em memoria fixa dividida
    // com o codigo do loop principal (area de overlay). Dentro da ISR ele podia
    // estragar o report de teclas; por isso roda SOMENTE aqui.
    while (budget-- && regen_done != regen_tick) {
        regen_done++;
        led_regen_one();
    }
}

bool indicators_update_step(keyboard_state_t *keyboard, uint8_t current_step)
{
    keyboard;
    current_step;

    if (current_step == 0) {
        if (boot_ignore_rgb > 0) {
            boot_ignore_rgb--;
        }
        if ((++host_idle_div & 15) == 0 && host_idle < 255) {
            host_idle++;
        }
    }

    // pede um passo da animacao; o calculo roda em indicators_task()
    regen_tick++;

#if defined(LED_DRIVE_DISABLE) && LED_DRIVE_DISABLE == 1
    // TESTE A/B: nao aciona nenhum LED (nem sink nem coluna). O scan continua
    // igual. Serve para confirmar se os fantasmas somem sem o drive de LED.
    (void)0;
#else
    if (led_row < LED_ROWS) {
        if (user_settings.led_power) {
            led_enable_sink();
            led_set_columns();
        }
    } else {
        led_enable_sink();
        led_set_columns();
    }
#endif

    if (++led_color >= 3) {
        led_color = 0;
        if (++led_row >= LED_SCAN_ROWS) {
            led_row = 0;
        }
    }

    return false;
}

void indicators_post_update()
{
    PWM00CON &= ~(1 << 5);
    indicators_pwm_enable();
}

static void led_regen_one()
{
    static __xdata uint16_t color_pos;

    if (host_rgb_active) {
        return;
    }

    if (regen_row < LED_ROWS) {
        if (user_settings.led_effect == FX_SOLID) {
            led_fb[regen_row][0][regen_col] = SCALE_BRI(user_settings.led_r);
            led_fb[regen_row][1][regen_col] = SCALE_BRI(user_settings.led_g);
            led_fb[regen_row][2][regen_col] = SCALE_BRI(user_settings.led_b);
        } else if (user_settings.led_effect == FX_CUSTOM) {
            color_pos = (uint16_t)regen_row * LED_COLS + regen_col;
            color_pos += color_pos << 1; // x3
            led_fb[regen_row][0][regen_col] = SCALE_BRI(app_colors[color_pos]);
            led_fb[regen_row][1][regen_col] = SCALE_BRI(app_colors[color_pos + 1]);
            led_fb[regen_row][2][regen_col] = SCALE_BRI(app_colors[color_pos + 2]);
        } else if (user_settings.led_effect < FX_OFF) {
            uint8_t h;

            switch (user_settings.led_effect) {
                case FX_HORIZONTAL:
                    h = (uint8_t)(col_hue[regen_col] + led_phase);
                    break;
                case FX_VERTICAL:
                    h = (uint8_t)(row_hue[regen_row] + led_phase);
                    break;
                case FX_RADIAL:
                default:
                    h = (uint8_t)(radial_index[regen_row][regen_col] + led_phase);
                    break;
            }

            if (h < 85) {
                led_fb[regen_row][0][regen_col] = SCALE_BRI(255 - h * 3);
                led_fb[regen_row][1][regen_col] = 0;
                led_fb[regen_row][2][regen_col] = SCALE_BRI(h * 3);
            } else if (h < 170) {
                h                               = (uint8_t)(h - 85);
                led_fb[regen_row][0][regen_col] = 0;
                led_fb[regen_row][1][regen_col] = SCALE_BRI(h * 3);
                led_fb[regen_row][2][regen_col] = SCALE_BRI(255 - h * 3);
            } else {
                h                               = (uint8_t)(h - 170);
                led_fb[regen_row][0][regen_col] = SCALE_BRI(h * 3);
                led_fb[regen_row][1][regen_col] = SCALE_BRI(255 - h * 3);
                led_fb[regen_row][2][regen_col] = 0;
            }
        }
    } else {
        if (user_settings.ul_effect == FX_SOLID) {
            led_ul_fb[0][regen_col] = user_settings.ul_brightness;
            led_ul_fb[1][regen_col] = user_settings.ul_brightness;
            led_ul_fb[2][regen_col] = user_settings.ul_brightness;
        } else if (user_settings.ul_effect < FX_OFF) {
            uint8_t h;
            switch (user_settings.ul_effect) {
                case FX_HORIZONTAL:
                    h = (uint8_t)(col_hue[regen_col] + ul_phase);
                    break;
                case FX_VERTICAL:
                    h = ul_phase;
                    break;
                case FX_RADIAL:
                default: {
                    uint8_t r = (regen_col < (LED_COLS / 2)) ? (uint8_t)((LED_COLS / 2 - 1) - regen_col) : (uint8_t)(regen_col - LED_COLS / 2);
                    h         = (uint8_t)((uint8_t)(r * 36) + ul_phase);
                    break;
                }
            }

            if (h < 85) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(255 - h * 3);
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(h * 3);
            } else if (h < 170) {
                h                       = (uint8_t)(h - 85);
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(h * 3);
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(255 - h * 3);
            } else {
                h                       = (uint8_t)(h - 170);
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(h * 3);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(255 - h * 3);
                led_ul_fb[2][regen_col] = 0;
            }
        } else {
            led_ul_fb[0][regen_col] = 0;
            led_ul_fb[1][regen_col] = 0;
            led_ul_fb[2][regen_col] = 0;
        }

        if (regen_col < UL_STATUS_COLS) {
            if (keyboard_state.led_state & (1 << 1)) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(50);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(120);
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(50);
            } else if (CONN_MODE_SWITCH) {
                led_ul_fb[0][regen_col] = SCALE_UL_BRI(255);
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(180);
                led_ul_fb[2][regen_col] = 0;
#ifdef RF_ENABLED
            } else if (keyboard_state.rf_link == RF_MODE_2_4G) {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = SCALE_UL_BRI(255);
                led_ul_fb[2][regen_col] = 0;
            } else {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = SCALE_UL_BRI(255);
#else
            } else {
                led_ul_fb[0][regen_col] = 0;
                led_ul_fb[1][regen_col] = 0;
                led_ul_fb[2][regen_col] = 0;
#endif
            }
        }
    }

    if (++regen_col >= LED_COLS) {
        regen_col = 0;
        regen_row++;
        if (regen_row == LED_UL_ROW) {
            led_phase = (uint8_t)(led_phase + user_settings.led_speed);
        } else if (regen_row >= LED_SCAN_ROWS) {
            ul_phase  = (uint8_t)(ul_phase + user_settings.ul_speed);
            regen_row = 0;
        }
    }
}

static void led_enable_sink()
{
    switch (led_row) {
        case 0:
            if (led_color == 0)
                RGB_R0R = 1;
            else if (led_color == 1)
                RGB_R0G = 1;
            else
                RGB_R0B = 1;
            break;
        case 1:
            if (led_color == 0)
                RGB_R1R = 1;
            else if (led_color == 1)
                RGB_R1G = 1;
            else
                RGB_R1B = 1;
            break;
        case 2:
            if (led_color == 0)
                RGB_R2R = 1;
            else if (led_color == 1)
                RGB_R2G = 1;
            else
                RGB_R2B = 1;
            break;
        case 3:
            if (led_color == 0)
                RGB_R3R = 1;
            else if (led_color == 1)
                RGB_R3G = 1;
            else
                RGB_R3B = 1;
            break;
        case 4:
            if (led_color == 0)
                RGB_R4R = 1;
            else if (led_color == 1)
                RGB_R4G = 1;
            else
                RGB_R4B = 1;
            break;
        case 5:
            if (led_color == 0)
                RGB_R5R = 1;
            else if (led_color == 1)
                RGB_R5G = 1;
            else
                RGB_R5B = 1;
            break;
        case LED_UL_ROW:
            if (led_color == 0)
                RGB_R5R = 1;
            else if (led_color == 1)
                RGB_R5G = 1;
            else
                RGB_R5B = 1;
            break;
    }
}

static void led_set_columns()
{
    __xdata uint8_t *fb = (led_row == LED_UL_ROW) ? led_ul_fb[led_color] : led_fb[led_row][led_color];

    SET_PWM_DUTY_2(LED_PWM_C0, LED_DUTY(fb[0]));
    SET_PWM_DUTY_2(LED_PWM_C1, LED_DUTY(fb[1]));
    SET_PWM_DUTY_2(LED_PWM_C2, LED_DUTY(fb[2]));
    SET_PWM_DUTY_2(LED_PWM_C3, LED_DUTY(fb[3]));
    SET_PWM_DUTY_2(LED_PWM_C4, LED_DUTY(fb[4]));
    SET_PWM_DUTY_2(LED_PWM_C5, LED_DUTY(fb[5]));
    SET_PWM_DUTY_2(LED_PWM_C6, LED_DUTY(fb[6]));
    SET_PWM_DUTY_2(LED_PWM_C7, LED_DUTY(fb[7]));
    SET_PWM_DUTY_2(LED_PWM_C8, LED_DUTY(fb[8]));
    SET_PWM_DUTY_2(LED_PWM_C9, LED_DUTY(fb[9]));
    SET_PWM_DUTY_2(LED_PWM_C10, LED_DUTY(fb[10]));
    SET_PWM_DUTY_2(LED_PWM_C11, LED_DUTY(fb[11]));
    SET_PWM_DUTY_2(LED_PWM_C12, LED_DUTY(fb[12]));
    SET_PWM_DUTY_2(LED_PWM_C13, LED_DUTY(fb[13]));
    SET_PWM_DUTY_2(LED_PWM_C14, LED_DUTY(fb[14]));
    SET_PWM_DUTY_2(LED_PWM_C15, LED_DUTY(fb[15]));
    SET_PWM_DUTY_2(LED_PWM_C16, LED_DUTY(fb[16]));
}

// Apaga tudo antes de reiniciar (interrupcoes ja desligadas).
void indicators_blank(void)
{
    indicators_pre_update();
}

void indicators_pwm_enable()
{
    PWM00CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_INT_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM01CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM02CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM03CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM04CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM05CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM10CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM11CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM12CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM13CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM14CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM15CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM20CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM21CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM22CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM23CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM24CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM25CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);

    PWM40CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM41CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
    PWM42CON = (uint8_t)(PWM_MODE_ENABLE_BIT | PWM_SS_BIT | PWM_CLK_DIV);
}

void indicators_pwm_disable()
{
    PWM00CON = (uint8_t)(PWM_CLK_DIV);
    PWM01CON = 0;
    PWM02CON = 0;
    PWM03CON = 0;
    PWM04CON = 0;
    PWM05CON = 0;

    PWM10CON = (uint8_t)(PWM_CLK_DIV);
    PWM11CON = 0;
    PWM12CON = 0;
    PWM13CON = 0;
    PWM14CON = 0;
    PWM15CON = 0;

    PWM20CON = (uint8_t)(PWM_CLK_DIV);
    PWM21CON = 0;
    PWM22CON = 0;
    PWM23CON = 0;
    PWM24CON = 0;
    PWM25CON = 0;

    PWM40CON = (uint8_t)(PWM_CLK_DIV);
    PWM41CON = 0;
    PWM42CON = 0;
}
