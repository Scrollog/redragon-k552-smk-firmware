# Redragon K552 ABNT2 (SH68F90A)

Everything known about this keyboard and how to run the SMK firmware on it.

**On the keyboard:** version 1, written and verified by reading the chip back. INFO was
tested on the real keyboard; the Fn keys, macros and other app commands only in the emulator.

**In this source:** version 2 (4 layers, more effects, repeating macros). It is **not on
the keyboard yet** and was tested only in the emulator.

## Summary

| Item | Value |
|---|---|
| MCU | SinoWealth SH68F90A (also labeled BYK916) |
| Program memory | 64 KB |
| USB | VID `0x1209`, PID `0x5552` (same as the NuPhy Air60) |
| Keys and LEDs | 6 rows x 17 columns matrix, one RGB LED per position |
| Code options | `A4E063C00F000088` |
| Wireless | the radio code is compiled in, but untested on this keyboard |
| SignalRGB plugin | `Redragon_K552_RGB.js` |
| Commands for an app | [redragon-k552-app.md](redragon-k552-app.md) |
| Windows app | [redragon-k552-smk-app](https://github.com/Scrollog/redragon-k552-smk-app) |

## Fn keys

| Fn + | Action |
|---|---|
| Esc | restart the keyboard (not the PC) |
| F1 / F2 / F3 | file explorer / browser / calculator |
| F4 | media player |
| F5 / F6 | previous / next track |
| F7 / F8 | play or pause / stop |
| F9 / F10 / F11 | mute / volume down / volume up |
| F12 | e-mail |
| Space | LEDs on or off |
| Up / Down arrow | more / less brightness |
| Left / Right arrow | slower / faster effect |
| Windows | lock or unlock the Windows key |
| Insert | next effect |

- Windows decides which programs F1, F2, F3, F4 and F12 open.
- The Windows key lock is cleared when the keyboard loses power.
- Light settings are saved automatically about 2 seconds after the last change. Only what
  the Fn key changed is saved.
- Layers 2 and 3 (Fn 2 and Fn 3) start empty. The app chooses their keys.
- While SignalRGB controls the lights, changing the effect or speed has no visible
  result. Brightness and LEDs on/off still work.
- **Factory reset:** plug in the cable while holding Backspace. This erases the settings,
  remapped keys, colors and macros. The number of the keyboard is kept.

## Light effects

In this order: radial, horizontal, vertical, solid color, one color per key, breathing,
wave and reaction to key press. The app chooses the colors of the last five.

When the PC stops sending colors (SignalRGB closed), the lights go dark after about 4 seconds
and stay dark. A Fn light key, the app, or new colors from the PC bring them back. While the
PC is asleep or off but the cable still has power, the lights are dark too.

Lock keys show their state, in every effect and also with SignalRGB colors:

| Key | LED |
|---|---|
| Caps Lock | dark while Caps Lock is off |
| Scroll Lock | dark while Scroll Lock is off |
| Windows | dark while the key is locked (Fn+Windows) |

The PC tells the keyboard whether Caps Lock and Scroll Lock are on. The keys are found by
their code on layer 0, so a remapped key keeps this behavior. Colors from the PC are
written already without these keys, so they do not flicker.

## MCU pins

### Key rows (inputs with pull-up)

| Row | Pin | Keys |
|---|---|---|
| 0 | P7.0 | Esc and F1 to F12 |
| 1 | P7.1 | numbers |
| 2 | P7.2 | QWERTY |
| 3 | P7.3 | ASDF |
| 4 | P5.3 | ZXCV |
| 5 | P5.4 | space bar |

### Columns (shared by keys and LEDs)

| Columns | Pins |
|---|---|
| 0 to 2 | P5.0, P5.1, P5.2 |
| 3 to 8 | P3.5, P3.4, P3.3, P3.2, P3.1, P3.0 |
| 9 to 14 | P2.5, P2.4, P2.3, P2.2, P2.1, P2.0 |
| 15 and 16 | P1.5, P1.4 |

The same columns are used to read the keys and to drive the LEDs (PWM).

### LED rows

| Row | Red | Green | Blue |
|---|---|---|---|
| 0 | P6.0 | P4.1 | P4.0 |
| 1 | P6.1 | P0.4 | P0.3 |
| 2 | P6.2 | P6.7 | P6.6 |
| 3 | P6.3 | P0.2 | P5.7 |
| 4 | P6.4 | P4.5 | P4.6 |
| 5 | P6.5 | P4.3 | P4.4 |

### Switches

| Pin | Function |
|---|---|
| P5.5 | 1 = USB, 0 = wireless |
| P5.6 | 1 = Mac, 0 = Windows |

With the switch in the wireless position, the keyboard **does not type over USB**. This
is intentional.

### Key positions

The row and column table is in
[layout.c](../../src/keyboards/redragon-k552/layouts/default/layout.c). The ABNT2 `\|`
key is on column 11, but its LED sits visually on column 1; this is corrected in
[led.map](../../src/keyboards/redragon-k552/led.map).

## USB channels

| Report id | Use | Usage page / usage |
|---|---|---|
| none | keyboard (6 keys) | `0x01` / `0x06` |
| 2 | media, volume and programs | `0x0C` / `0x01` |
| 5 | enter the bootloader (ISP) | `0xFF00` / `0x01` |
| 6 | keyboard (NKRO) | `0x01` / `0x06` |
| 7 | diagnostic messages | |
| 8 | live colors (SignalRGB) | `0xFF00` / `0x02` |
| 9 | configuration app | `0xFF55` / `0x01` |

Live colors arrive through endpoint 2, at about 12 frames per second at most.

## Memory map

| Address | Content |
|---|---|
| `0x0000` to `0xE1FF` | program (capped by the linker) |
| `0xE200` | number of the keyboard |
| `0xE400` | keymap, layers 2 and 3 |
| `0xE600` | macros |
| `0xE800` | per-key colors |
| `0xEA00` | keymap, layers 0 and 1 |
| `0xEC00` | light settings |
| `0xEFFC` | jump used by the bootloader: **never erase this sector** |
| `0xF000` to `0xFFFF` | bootloader |

Flashing the firmware again erases everything that was saved.

Version 2 uses 28,283 bytes of program and 3,716 of the 4,096 bytes of external RAM.

Internal RAM is almost full. New variables should be `__xdata`, and code that runs in an
interrupt must not use the memory area the compiler shares between functions (overlay).

## Ghost keys: causes and fixes

| Cause | Fix |
|---|---|
| Color math and USB copies ran in interrupts and used the same memory as the key report code | the math moved to the main loop and the copies use their own memory |
| Rows were still low when the next column was read | 40 µs wait with every column high |
| A single bad read counted as a key press | a key must read the same in 3 scans in a row |
| The read of the first columns could be lost | every column that is read is always published |
| Wrong names in the row pull-up setup | corrected |

## Building

On Windows, only Python and [SDCC](https://sdcc.sourceforge.net/) (tested with 4.6.0) are
needed:

```powershell
python tools/build_windows.py
```

The result is `build_redragon-k552/redragon-k552_default_smk.hex`. **That folder has the
version that is on the keyboard**, so version 2 goes in another one:

```powershell
python tools/build_windows.py --out build_k552_v2
```

With Meson and Ninja:

```powershell
meson setup build
meson compile -C build redragon-k552_default_smk.hex
```

## Testing without the keyboard

The MCU emulator is in `tools/emulador_k552`. Each test takes a few minutes.

```powershell
python tools/emulador_k552/test_fn_app.py build_k552_v2
python tools/emulador_k552/test_leds.py build_k552_v2
python tools/emulador_k552/test_v2.py build_k552_v2
```

To look for ghost keys on the real keyboard, under the same load as SignalRGB:

```powershell
python tools/signalrgb_simulator.py
```

## Flashing

Use [sinodude](https://github.com/carlossless/sinodude) with an Arduino Uno or Nano
running `sinodude-serial`. Replace `COM5` with the port of your Arduino.

| Arduino | MCU |
|---|---|
| D2 | TDO |
| D3 | TMS |
| D4 | TDI |
| D5 | TCK |
| GND | GND |
| 5V | VCC (with `sinodude-serial` built with `external-vcc`) |

**Before:** close SignalRGB, unplug the USB cable from the keyboard and keep a copy of
the chip:

```powershell
sinodude read -c sinodude-serial -p sh68f90a --port COM5 backup.hex
```

**Write** (erases the whole chip):

```powershell
sinodude write -c sinodude-serial -p sh68f90a --port COM5 --customer_option "A4E063C00F000088" build_redragon-k552/redragon-k552_default_smk.hex
```

**After:** read the chip several times and compare with the file you wrote. Turn off the
power and remove **all** Arduino wires, including GND, before plugging in the USB cable.

The reader sometimes gets 5 to 35 bytes wrong, in places that change on every read, and
`write` then reports a verification error. If several reads match the file, the write is
good.

### Meaning of the code options

`A4E063C00F000088` comes from the NuPhy Air60. Without it, Windows does not detect the
USB device.

| Byte | Main options |
|---|---|
| `A4` | P0.2 used as an IO pin |
| `E0` | low voltage reset enabled |
| `63` | internal oscillators: 24 MHz and 128 kHz |
| `C0` | watchdog enabled; ISP mode only through P6.3 and P6.4 |
| `0F` | maximum LED current (380 mA on Port 6) |
| `88` | memory region sizes |

## Known issues

- `delay_ms()` lasts only about 1 ms, whatever value is requested: `delay_us()` uses
  registers R6 and R7, where the compiler keeps the count. It was not fixed because the
  version tested on the keyboard already behaved this way.
- After power up, SignalRGB colors are ignored for about 1 second (18 seconds in version 1).
