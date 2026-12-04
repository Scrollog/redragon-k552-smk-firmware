// esp32_ghost_probe -- captura a forma de onda de uma sense line do K552 (P7_0)
// durante a leitura da coluna alvo, sincronizada por um trigger de hardware
// (P7_4) gerado pelo firmware SMK em build DEBUG.
//
// Plataforma: ESP32 CLASSICO, Arduino-ESP32 core v3.x (API analogContinuous).
//
// LIGACAO (todas com TERRA COMUM entre ESP32 e teclado):
//   * As linhas P7 do SH68F90A estao em ~5V (opcao IOV). O ADC do ESP32 aguenta
//     no MAXIMO 3.3V -> use DIVISOR 2:1 (ex.: 10k em serie + 10k para GND) em
//     CADA sinal. 5V -> 2.5V, seguro.
//
//   P7_0 (sense, linha 0) --[10k]--+--[10k]-- GND
//                                  |
//                                  +--> GPIO34 (ADC1_CH6, SENSE_PIN)
//
//   P7_4 (trigger)        --[10k]--+--[10k]-- GND
//                                  |
//                                  +--> GPIO27 (TRIG_PIN)
//
//   GND do teclado -------------------- GND do ESP32
//
// USO: abra o Serial Monitor a 921600. A cada leitura da coluna 15 o firmware
// pulsa P7_4; o ESP32 imprime um bloco CSV "us,adc" com a janela capturada.
// Cole alguns blocos de volta para mim.

#include "esp_adc/adc_continuous.h"

// ---- config ----
static const int      SENSE_GPIO   = 34;       // ADC1_CH6 (input-only)
static const int      TRIG_GPIO    = 27;
static const uint32_t SAMPLE_HZ    = 1000000;  // 1 MHz -> 1 amostra/us
static const int      RING_LEN     = 512;      // amostras no buffer rolante
static const int      PRE_SAMPLES  = 64;       // amostras antes do trigger
static const int      POST_SAMPLES = 256;      // amostras depois do trigger (~256us)

// ---- ring buffer de amostras ----
static volatile uint16_t ring[RING_LEN];
static volatile uint32_t ring_wpos = 0;        // proxima posicao de escrita (monotonica)

// ---- trigger ----
static volatile uint32_t trig_wpos = 0;
static volatile bool     trig_hit  = false;
static volatile uint32_t last_trig_ms = 0;

static adc_continuous_handle_t adc_handle = NULL;

void IRAM_ATTR onTrigger() {
  // marca a posicao do ring no instante do trigger
  trig_wpos = ring_wpos;
  trig_hit  = true;
}

static void adc_setup() {
  adc_continuous_handle_cfg_t hcfg = {
    .max_store_buf_size = 4096,
    .conv_frame_size    = 256,
  };
  adc_continuous_new_handle(&hcfg, &adc_handle);

  adc_digi_pattern_config_t pat = {};
  pat.atten     = ADC_ATTEN_DB_12;   // faixa ~0..3.3V
  pat.channel   = ADC_CHANNEL_6;     // GPIO34
  pat.unit      = ADC_UNIT_1;
  pat.bit_width = ADC_BITWIDTH_12;

  adc_continuous_config_t ccfg = {
    .pattern_num    = 1,
    .adc_pattern    = &pat,
    .sample_freq_hz = SAMPLE_HZ,
    .conv_mode      = ADC_CONV_SINGLE_UNIT_1,
    .format         = ADC_DIGI_OUTPUT_FORMAT_TYPE1,
  };
  adc_continuous_config(adc_handle, &ccfg);
  adc_continuous_start(adc_handle);
}

void setup() {
  Serial.begin(921600);
  delay(200);
  pinMode(TRIG_GPIO, INPUT);
  attachInterrupt(TRIG_GPIO, onTrigger, RISING);
  adc_setup();
  Serial.println("# esp32_ghost_probe pronto. Aguardando trigger na coluna 15...");
  Serial.println("# formato: us,adc  (adc 0..4095 ~ 0..3.3V ; lembre do divisor 2:1)");
}

void loop() {
  // drena o ADC continuo para o ring buffer
  static uint8_t buf[256 * sizeof(adc_digi_output_data_t)];
  uint32_t got = 0;
  if (adc_continuous_read(adc_handle, buf, sizeof(buf), &got, 0) == ESP_OK) {
    int n = got / sizeof(adc_digi_output_data_t);
    for (int i = 0; i < n; i++) {
      adc_digi_output_data_t *d = (adc_digi_output_data_t *)&buf[i * sizeof(adc_digi_output_data_t)];
      ring[ring_wpos % RING_LEN] = d->type1.data;
      ring_wpos++;
    }
  }

  // quando dispara, espera encher POST_SAMPLES e imprime a janela
  if (trig_hit) {
    uint32_t need = trig_wpos + POST_SAMPLES;
    if (ring_wpos >= need) {
      // throttle: no maximo ~5 blocos/s para nao afogar a serial
      if (millis() - last_trig_ms > 200) {
        last_trig_ms = millis();
        uint32_t start = trig_wpos - PRE_SAMPLES;
        Serial.println("=== BLOCO ===");
        for (uint32_t p = start; p < trig_wpos + POST_SAMPLES; p++) {
          long us = (long)p - (long)trig_wpos; // t=0 no trigger, 1us/amostra
          Serial.print(us);
          Serial.print(',');
          Serial.println(ring[p % RING_LEN]);
        }
      }
      trig_hit = false;
    }
  }
}
