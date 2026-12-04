# Redragon K552: guia para o aplicativo

Este guia explica como um programa no PC (por exemplo, um app Tauri) conversa com o
teclado para trocar teclas, cores, efeitos e macros.

Tudo aqui foi testado só no **emulador**, ainda não no teclado real.

## Como abrir o teclado

| Item | Valor |
|---|---|
| VID / PID | `0x1209` / `0x5552` |
| Usage page / usage | `0xFF55` / `0x01` |
| Report id | `9`, nos dois sentidos |
| Tamanho do pacote | 32 bytes, contando o report id |

No Tauri (Rust), use o crate `hidapi`: liste os dispositivos, escolha o que tem esse VID,
PID e usage page, e abra pelo `path()`. O Windows mostra o teclado como vários
dispositivos HID. Só esse serve para os comandos.

## Pedido e resposta

O app manda um pedido e espera a resposta antes de mandar outro. Se mandar dois juntos,
o segundo é ignorado. Use um tempo limite de **2 segundos** (gravar tudo leva ~0,1 s no
emulador) e ignore respostas com `cmd` ou `seq` diferentes do pedido.

```
pedido:   [9] [cmd] [seq] [argumentos ...]         completar com zeros ate 32 bytes
resposta: [9] [cmd] [seq] [status] [28 bytes de dados]
```

- `seq`: número qualquer escolhido pelo app; volta igual na resposta.
- `status`: `0` certo, `1` comando desconhecido, `2` argumento errado.
- Números de 16 bits: byte baixo primeiro.

## Comandos

| cmd | Nome | Argumentos | Resposta |
|---|---|---|---|
| 1 | INFO | nenhum | veja abaixo |
| 2 | READ | região, posição (16 bits), tamanho (1 a 28) | os dados |
| 3 | WRITE | região, posição (16 bits), tamanho (1 a 25), dados | só o status |
| 4 | SAVE | máscara de regiões | só o status |
| 5 | RESET | `0xA5`, máscara de regiões | só o status |
| 6 | RESTART | letras `R` `S` `T` | nenhuma: o teclado reinicia |

- **WRITE** vale na hora, mas some ao desligar. **SAVE** grava na memória permanente.
- **SAVE gasta a memória.** Grave só quando a pessoa confirmar, nunca a cada clique.
- **RESET** volta a região ao padrão e apaga o que estava gravado.
- Máscara: bit 0 = região 0, bit 1 = região 1... (`15` = todas).

Dados do INFO (posição dentro dos 28 bytes):

| Posição | Conteúdo |
|---|---|
| 0 | versão do protocolo (1) |
| 1, 2 | versão do firmware (1, 0) |
| 3, 4 | linhas (6), colunas (17) |
| 5 | camadas (2) |
| 6 | número de macros (16) |
| 7 | número de efeitos (5) |
| 8, 9 | tamanho da região 0 (10) |
| 10, 11 | tamanho da região 1 (408) |
| 12, 13 | tamanho da região 2 (306) |
| 14, 15 | tamanho da região 3 (480) |

O app deve conferir a versão do protocolo e usar os tamanhos do INFO.

## Região 0: ajustes (10 bytes)

| Byte | Conteúdo |
|---|---|
| 0 | efeito: 0 radial, 1 horizontal, 2 vertical, 3 cor única, 4 uma cor por tecla |
| 1 | brilho, 0 a 255 (o app deve usar no mínimo 31; abaixo disso fica quase tudo escuro) |
| 2 | velocidade, 1 a 16 |
| 3, 4, 5 | reservados (luz inferior; o K552 não usa) |
| 6 | LEDs: 1 ligados, 0 apagados |
| 7, 8, 9 | R, G, B do efeito "cor única" |

O teclado corrige efeito, velocidade e liga/desliga fora da faixa. Se a pessoa mexer pelas teclas Fn, o teclado
grava sozinho uns 2 segundos depois.

## Região 1: teclas (408 bytes)

Duas camadas: 0 = normal, 1 = com Fn. Cada tecla usa 2 bytes.

```
posicao = (camada * 6 * 17 + linha * 17 + coluna) * 2
```

A tabela de linhas e colunas está em
`src/keyboards/redragon-k552/layouts/default/layout.c`.

| Código | Significado |
|---|---|
| `0x0000` | não faz nada |
| `0x0001` | usa a tecla da camada de baixo |
| `0x0004` a `0x00A4` | teclas comuns (os números padrão USB HID) |
| `0x00A8` mudo, `0x00A9` volume +, `0x00AA` volume − | som |
| `0x00AB` próxima, `0x00AC` anterior, `0x00AD` parar, `0x00AE` tocar/pausar, `0x00AF` player | mídia |
| `0x00B1` e-mail, `0x00B2` calculadora, `0x00B3` explorador, `0x00B5` navegador | programas |
| `0x00E0` a `0x00E7` | Ctrl, Shift, Alt, Win (esquerda e direita) |
| `0x5221` | tecla Fn |
| `0x7E44` / `0x7E45` | próximo efeito / efeito anterior |
| `0x7E46` / `0x7E47` | mais / menos brilho |
| `0x7E48` / `0x7E49` | mais / menos velocidade |
| `0x7E4D` | liga ou apaga os LEDs |
| `0x7E4E` | trava ou libera a tecla Windows |
| `0x7E4F` | reinicia o teclado |
| `0x7E50` a `0x7E5F` | macro 0 a macro 15 |

Cuidado: o app deve sempre deixar uma tecla Fn no mapa. Se a pessoa se perder, basta
ligar o cabo **segurando Backspace**: o teclado volta ao padrão de fábrica e apaga
teclas, cores e macros gravadas.

## Região 2: uma cor por tecla (306 bytes)

```
posicao = (linha * 17 + coluna) * 3      bytes: R, G, B
```

As cores aparecem quando o efeito é o 4. Para mudar um LED, escreva 3 bytes.

## Região 3: macros (480 bytes para as 16 juntas)

Cada passo tem 2 bytes. Um `0` sozinho encerra a macro. A macro 1 começa logo depois
do `0` da macro 0, e assim por diante. Uma macro vazia é só um `0`.

| Passo | Significado |
|---|---|
| `1, tecla` | aperta e segura |
| `2, tecla` | solta |
| `3, tecla` | aperta e solta |
| `4, n` | espera n x 10 ms (aproximado) |

`tecla` é um código comum (`0x04` a `0xA4`) ou um modificador (`0xE0` a `0xE7`).
No máximo 8 teclas seguradas ao mesmo tempo. O que sobrar apertado é solto no fim.

Exemplo, macro 0 = Ctrl+C e macro 1 = "oi":

```
01 E0  03 06  02 E0  00      macro 0
03 12  03 0C  00             macro 1
```

Ao trocar macros, escreva a região inteira e só depois mande o SAVE.

## Cores ao vivo (como o SignalRGB)

O report `8` manda o teclado inteiro de uma vez: 306 bytes depois do id. Para cada linha
vêm 17 verdes, 17 vermelhos e 17 azuis, **nessa ordem**. O limite é de uns 12 quadros por
segundo. Depois de ~4 segundos sem quadros, o teclado volta ao efeito dele. Nos primeiros
~18 segundos após ligar, os quadros são ignorados.

No Windows esse report aparece como outro dispositivo HID do mesmo teclado: usage page
`0xFF00`, usage `0x02`. O app e o SignalRGB não devem mandar cores ao mesmo tempo.

## Onde está no código

| Arquivo | O que tem |
|---|---|
| `src/keyboards/redragon-k552/app.c`, `app.h` | comandos, regiões e macros |
| `src/keyboards/redragon-k552/kbdef.h` | códigos próprios (novos só no fim da lista) |
| `src/platform/sh68f90a/flash.c`, `flash.h` | gravação permanente |
| `src/keyboards/redragon-k552/layouts/default/indicators.c` | efeitos de luz |
