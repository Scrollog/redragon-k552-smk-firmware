# Redragon K552 (BYK916 / SH68F90A)

## Visão Geral e Descobertas de Hardware

- **MCU:** SinoWealth SH68F90A (também rotulado como BYK916).
- **Programador:** Arduino Nano rodando o firmware `sinodude-serial` conectado na porta serial (ex: `COM4`).
- **Compatibilidade:** Compartilha a mesma plataforma de hardware e controlador base do **NuPhy Air60**.

---

## Code Options Críticos (Fuses do Microcontrolador)

Para o teclado enumerar corretamente no Windows via USB e fornecer corrente suficiente para a matriz de LEDs sem sofrer brownout, o chip **PRECISA** ser gravado com a seguinte string de Code Options do NuPhy Air60:

**Code Option String:** `A4E063C00F000088`

### Detalhamento dos Bytes:
- **`A4`**: `OP_OSCDRIVE=2` (Cristal 4MHz ou 8-12MHz), `OP_RST=1` (P0.2 como IO).
- **`E0`**: `OP_LVREN=1` (LVR Habilitado em 3.7V).
- **`63`**: `OP_OSC=3` (Oscilador duplo: 128KHz RC interno + 24MHz RC interno para USB).
- **`C0`**: `OP_ISP=1`, `OP_ISPPIN=1` (Modo ISP depende dos pinos, não trava o bootloader no boot).
- **`0F`**: `OP_SINK1=3` (380mA máx no Port6), `OP_SINK0=3` (50mA máx no P4.7/Port7).
- **`88`**: Tamanho das regiões de memória/ISP.

---

## Comandos de Gravação (Flashing via Sinodude)

Para regravar o chip via Arduino (`sinodude-serial` na `COM4`), utilize sempre a seguinte sequência:

### 1. Mass Erase (Limpeza)
```powershell
& "C:\caminho\sinodude\bin\sinodude.exe" erase -c sinodude-serial -p sh68f90a --port COM4
```

### 2. Gravando Firmware com Code Options
```powershell
& "C:\caminho\sinodude\bin\sinodude.exe" write -c sinodude-serial -p sh68f90a --port COM4 --customer_option "A4E063C00F000088" "C:\caminho\smk\build\redragon-k552_default_smk.hex"
```

---

## Notas de Compilação
- O firmware deve ser compilado via Meson/Ninja:
  ```powershell
  ninja -C build redragon-k552_default_smk.hex
  ```
