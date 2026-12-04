# Redragon K552 ABNT2 (SH68F90A)

Tudo o que se sabe sobre este teclado e como usar o firmware SMK nele.

**Situação da versão atual:** gravada no teclado e conferida lendo o chip de volta. As
teclas Fn, os macros e os comandos do app foram testados no simulador. O teste completo
no teclado real ainda não foi registrado aqui.

## Resumo

| Item | Valor |
|---|---|
| Chip | SinoWealth SH68F90A (também marcado BYK916) |
| Memória do programa | 64 KB |
| USB | VID `0x1209`, PID `0x5552` (o mesmo do NuPhy Air60) |
| Teclas e LEDs | matriz de 6 linhas x 17 colunas, um LED RGB por posição |
| Opções do chip | `A4E063C00F000088` |
| Modo sem fio | o código do rádio é compilado, mas não foi testado neste teclado |
| Plugin do SignalRGB | `Redragon_K552_RGB.js` |
| Comandos para um app | [redragon-k552-app.md](redragon-k552-app.md) |

## Teclas Fn

| Fn + | O que faz |
|---|---|
| Esc | reinicia o teclado (não o PC) |
| F1 / F2 / F3 | Explorer / navegador / calculadora |
| F4 | player de mídia |
| F5 / F6 | música anterior / próxima |
| F7 / F8 | tocar ou pausar / parar |
| F9 / F10 / F11 | mudo / volume − / volume + |
| F12 | e-mail |
| Espaço | liga ou apaga os LEDs |
| Seta para cima / baixo | mais / menos luz |
| Seta esquerda / direita | efeito mais lento / mais rápido |
| Windows | trava ou libera a tecla Windows |
| Insert | próximo efeito |

- O Windows escolhe quais programas F1, F2, F3, F4 e F12 abrem.
- A trava da tecla Windows some ao desligar o teclado.
- Os ajustes de luz são gravados sozinhos uns 2 segundos depois da última mudança.
- Enquanto o SignalRGB controla as luzes, trocar efeito ou velocidade não muda nada na
  hora. Brilho e liga/apaga continuam valendo.
- **Voltar ao padrão de fábrica:** ligue o cabo segurando Backspace. Isso apaga os ajustes,
  as teclas trocadas, as cores e os macros.

## Efeitos de luz

Radial, horizontal, vertical, cor única e uma cor por tecla. Os dois últimos usam cores
escolhidas pelo app.

## Ligações do chip

### Linhas das teclas (entradas com pull-up)

| Linha | Pino | Teclas |
|---|---|---|
| 0 | P7.0 | Esc e F1 a F12 |
| 1 | P7.1 | números |
| 2 | P7.2 | QWERTY |
| 3 | P7.3 | ASDF |
| 4 | P5.3 | ZXCV |
| 5 | P5.4 | espaço |

### Colunas (das teclas e dos LEDs)

| Colunas | Pinos |
|---|---|
| 0 a 2 | P5.0, P5.1, P5.2 |
| 3 a 8 | P3.5, P3.4, P3.3, P3.2, P3.1, P3.0 |
| 9 a 14 | P2.5, P2.4, P2.3, P2.2, P2.1, P2.0 |
| 15 e 16 | P1.5, P1.4 |

As mesmas colunas servem para ler as teclas e para acender os LEDs (PWM).

### Linhas dos LEDs

| Linha | Vermelho | Verde | Azul |
|---|---|---|---|
| 0 | P6.0 | P4.1 | P4.0 |
| 1 | P6.1 | P0.4 | P0.3 |
| 2 | P6.2 | P6.7 | P6.6 |
| 3 | P6.3 | P0.2 | P5.7 |
| 4 | P6.4 | P4.5 | P4.6 |
| 5 | P6.5 | P4.3 | P4.4 |

### Chaves

| Pino | Função |
|---|---|
| P5.5 | 1 = USB, 0 = sem fio |
| P5.6 | 1 = Mac, 0 = Windows |

Com a chave na posição sem fio, o teclado **não digita pelo USB**. É de propósito.

### Onde fica cada tecla

A tabela de linhas e colunas está em
[layout.c](../../src/keyboards/redragon-k552/layouts/default/layout.c). A tecla `\|` do
ABNT2 está na coluna 11, mas o LED dela fica visualmente na coluna 1; isso é corrigido
em [led.map](../../src/keyboards/redragon-k552/led.map).

## Canais USB

| Report id | Uso | Usage page / usage |
|---|---|---|
| sem id | teclado (6 teclas) | `0x01` / `0x06` |
| 2 | mídia, volume e programas | `0x0C` / `0x01` |
| 5 | entrar no bootloader (ISP) | `0xFF00` / `0x01` |
| 6 | teclado (NKRO) | `0x01` / `0x06` |
| 7 | mensagens de diagnóstico | |
| 8 | cores ao vivo (SignalRGB) | `0xFF00` / `0x02` |
| 9 | app de configuração | `0xFF55` / `0x01` |

As cores ao vivo chegam pelo endpoint 2, no máximo uns 12 quadros por segundo.

## Memória

| Endereço | Conteúdo |
|---|---|
| `0x0000` a `0xE5FF` | programa (o compilador não deixa passar disso) |
| `0xE600` | macros |
| `0xE800` | cores por tecla |
| `0xEA00` | teclas |
| `0xEC00` | ajustes de luz |
| `0xEFFC` | salto usado pelo bootloader: **nunca apagar este setor** |
| `0xF000` a `0xFFFF` | bootloader |

Gravar o firmware de novo apaga tudo o que estava salvo.

A RAM interna está no limite. Variáveis novas devem ser `__xdata`, e o código que roda em
interrupção não pode usar a área de memória dividida do compilador (overlay).

## Por que havia teclas fantasmas, e o que foi feito

| Causa | Correção |
|---|---|
| A conta das cores e as cópias do USB rodavam na interrupção e usavam a mesma memória do envio de teclas | as contas foram para o laço principal e as cópias usam memória própria |
| As linhas ainda estavam em nível baixo quando a coluna seguinte era lida | espera de 40 µs com todas as colunas em nível alto |
| Uma leitura ruim já valia como tecla | a tecla precisa aparecer igual em 3 leituras seguidas |
| A leitura das primeiras colunas podia se perder | toda coluna lida é sempre publicada |
| Nomes errados no pull-up das linhas | corrigidos |

## Compilar

No Windows, basta ter Python e [SDCC](https://sdcc.sourceforge.net/) (testado com 4.6.0):

```powershell
python tools/build_windows.py
```

O resultado é `build_redragon-k552/redragon-k552_default_smk.hex`. Com Meson e Ninja:

```powershell
meson setup build
meson compile -C build redragon-k552_default_smk.hex
```

## Testar sem o teclado

O simulador do chip está em `tools/emulador_k552`. Cada teste leva alguns minutos.

```powershell
python tools/emulador_k552/test_fn_app.py
python tools/emulador_k552/test_leds.py
```

Para testar teclas fantasmas no teclado real, com a mesma carga do SignalRGB:

```powershell
python tools/simulador_signalrgb.py
```

## Gravar no chip

Use o [sinodude](https://github.com/carlossless/sinodude) com um Arduino Uno ou Nano
rodando `sinodude-serial`. Troque `COM5` pela porta do seu Arduino.

| Arduino | Chip |
|---|---|
| D2 | TDO |
| D3 | TMS |
| D4 | TDI |
| D5 | TCK |
| GND | GND |
| 5V | VCC (com `sinodude-serial` compilado com `external-vcc`) |

**Antes:** feche o SignalRGB, tire o cabo USB do teclado e guarde uma cópia do chip:

```powershell
sinodude read -c sinodude-serial -p sh68f90a --port COM5 copia.hex
```

**Gravar** (apaga o chip inteiro):

```powershell
sinodude write -c sinodude-serial -p sh68f90a --port COM5 --customer_option "A4E063C00F000088" build_redragon-k552/redragon-k552_default_smk.hex
```

**Depois:** leia o chip várias vezes e compare com o arquivo gravado. Desligue a
alimentação e tire **todos** os fios do Arduino, inclusive o GND, antes de ligar o USB.

O leitor às vezes erra de 5 a 35 bytes, em lugares que mudam a cada leitura, e o `write`
acusa erro de conferência. Se várias leituras saírem iguais ao arquivo, a gravação está
certa.

### O que as opções do chip significam

`A4E063C00F000088` vem do NuPhy Air60. Sem elas, o USB não é reconhecido pelo Windows.

| Byte | Principais opções |
|---|---|
| `A4` | P0.2 usado como pino comum |
| `E0` | proteção contra tensão baixa ligada |
| `63` | osciladores internos: 24 MHz e 128 kHz |
| `C0` | watchdog ligado; modo ISP só por P6.3 e P6.4 |
| `0F` | corrente máxima para os LEDs (380 mA no Port 6) |
| `88` | tamanho das regiões de memória |

## Defeitos conhecidos

- `delay_ms()` dura só cerca de 1 ms, qualquer que seja o valor pedido: `delay_us()` usa
  os registradores R6 e R7, onde o compilador guarda a contagem. Não foi corrigido porque
  a versão testada no teclado já era assim.
- Logo após ligar, as cores do SignalRGB são ignoradas por uns 18 segundos.
