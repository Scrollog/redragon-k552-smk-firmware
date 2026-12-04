# Redragon K552: app guide

This guide explains how a program on the PC (a Tauri app, for example) talks to the
keyboard to change keys, colors, effects and macros.

The Windows app that uses this protocol is
[redragon-k552-smk-app](https://github.com/Scrollog/redragon-k552-smk-app).

This is **protocol 2**. It was tested only in the **emulator** and is not on the real
keyboard yet. Of protocol 1, only INFO was tested on the real keyboard.

## What changed from protocol 1

| Change | Where |
|---|---|
| Model and number of the keyboard | INFO, command 8 |
| Unsaved regions, PC colors, locked Windows key | command 7 |
| 4 layers (the keymap has 816 bytes) | region 1 |
| 3 more effects | region 0 |
| Media keys and repeat modes in macros | region 3 |
| Fn light keys save only what they change | region 0 |
| PC colors accepted about 1 s after power up, not 18 s | live colors |
| Dark when the PC stops sending colors or goes to sleep | live colors |
| Caps Lock, Scroll Lock and Windows LEDs show the key state | region 0 |

Macros, colors and settings from protocol 1 stay valid. An old keymap fits in layers 0 and 1.

## Opening the keyboard

| Item | Value |
|---|---|
| VID / PID | `0x1209` / `0x5552` |
| Usage page / usage | `0xFF55` / `0x01` |
| Report id | `9`, in both directions |
| Packet size | 32 bytes, including the report id |

In Tauri (Rust), use the `hidapi` crate: list the devices, pick the one with this VID, PID
and usage page, and open it by its `path()`. Windows shows the keyboard as several HID
devices. Only this one accepts the commands.

## Request and reply

The app sends one request and waits for the reply before sending the next one. If two are
sent together, the second one is ignored. Use a **2 second** timeout (saving everything
takes about 0.1 s in the emulator) and ignore replies whose `cmd` or `seq` do not match
the request.

```
request: [9] [cmd] [seq] [arguments ...]          pad with zeros up to 32 bytes
reply:   [9] [cmd] [seq] [status] [28 data bytes]
```

- `seq`: any number chosen by the app; it comes back unchanged in the reply.
- `status`: `0` ok, `1` unknown command, `2` bad argument.
- 16-bit numbers: low byte first.

## Commands

| cmd | Name | Arguments | Reply |
|---|---|---|---|
| 1 | INFO | none | see below |
| 2 | READ | region, offset (16 bits), length (1 to 28) | the data |
| 3 | WRITE | region, offset (16 bits), length (1 to 25), data | status only |
| 4 | SAVE | region mask | status only |
| 5 | RESET | `0xA5`, region mask | status only |
| 6 | RESTART | letters `R` `S` `T` | none: the keyboard restarts |
| 7 | STATUS | none | see below |
| 8 | NUMBER | letters `I` `D`, 4 bytes | status only |

- **WRITE** takes effect right away, but is lost at power off. **SAVE** stores it in
  permanent memory.
- **SAVE wears the memory.** Save only when the person confirms, never on every click.
- **RESET** restores the region defaults and erases what was saved.
- Mask: bit 0 = region 0, bit 1 = region 1... (`15` = all).
- WRITE to region 1 or 3, and RESET, stop a macro that is playing.
- **NUMBER** gives the keyboard its own number and stores it right away. All zeros is
  refused. The number survives RESET and Backspace at plug-in; flashing erases it.

INFO data (position inside the 28 bytes):

| Position | Content |
|---|---|
| 0 | protocol version (2) |
| 1, 2 | firmware version (2, 0) |
| 3, 4 | rows (6), columns (17) |
| 5 | layers (4) |
| 6 | number of macros (16) |
| 7 | number of effects (8) |
| 8, 9 | size of region 0 (10) |
| 10, 11 | size of region 1 (816) |
| 12, 13 | size of region 2 (306) |
| 14, 15 | size of region 3 (480) |
| 16 to 19 | model: the letters `K552` |
| 20 to 23 | number of this keyboard, as it was sent; all zeros = none |

The app should check the protocol version and use the sizes from INFO.

STATUS data:

| Position | Content |
|---|---|
| 0 | unsaved regions (same mask as SAVE): what is in use differs from what a power cycle would bring back |
| 1 | bit 0: the keyboard is showing colors from the PC; bit 1: the Windows key is locked |

STATUS takes up to about 0.2 s in the emulator. The keys and lights keep working meanwhile.

While the PC is asleep or off but the cable still has power, all lights are dark. They come
back when the PC wakes up.
Right after power up, bit 0 stays 0 for about 1 s, because PC colors are ignored then.

## Region 0: settings (10 bytes)

| Byte | Content |
|---|---|
| 0 | effect: 0 radial, 1 horizontal, 2 vertical, 3 solid color, 4 one color per key, 5 breathing, 6 wave, 7 reaction to key press |
| 1 | brightness, 0 to 255 (the app should use at least 31; below that it is almost dark) |
| 2 | speed, 1 to 16 |
| 3, 4, 5 | reserved (underglow; not used by the K552) |
| 6 | LEDs: 1 on, 0 off |
| 7, 8, 9 | R, G, B of effects 3, 5, 6 and 7 |

In every effect, and with live colors too, the LEDs of Caps Lock and Scroll Lock are dark
while those are off, and the LED of the Windows key is dark while that key is locked. The
keys are found by their code on layer 0 (`0x0039`, `0x0047`, `0x00E3`, `0x00E7`).

The keyboard corrects out-of-range effect, speed and on/off values. When the person uses
the Fn keys, the keyboard saves by itself about 2 seconds later, but **only the bytes that
the key changed**. Other values that the app is testing stay unsaved. Next effect changes
bytes 0 and 6.

## Region 1: keymap (816 bytes)

Four layers: 0 = normal, 1 = with Fn, 2 = with Fn 2, 3 = with Fn 3. Each key uses 2 bytes.
Layers 2 and 3 start empty (all `0x0001`).

```
offset = (layer * 6 * 17 + row * 17 + column) * 2
```

The row and column table is in
`src/keyboards/redragon-k552/layouts/default/layout.c`.

| Code | Meaning |
|---|---|
| `0x0000` | does nothing |
| `0x0001` | uses the key from layer 0 (do not use it on layer 0) |
| `0x0004` to `0x00A4` | regular keys (standard USB HID numbers) |
| `0x00A8` mute, `0x00A9` volume up, `0x00AA` volume down | sound |
| `0x00AB` next, `0x00AC` previous, `0x00AD` stop, `0x00AE` play/pause, `0x00AF` player | media |
| `0x00B1` e-mail, `0x00B2` calculator, `0x00B3` file explorer, `0x00B5` browser | programs |
| `0x00E0` to `0x00E7` | Ctrl, Shift, Alt, Win (left and right) |
| `0x5221` / `0x5222` / `0x5223` | Fn / Fn 2 / Fn 3: layer 1 / 2 / 3 while held |
| `0x7E44` / `0x7E45` | next effect / previous effect |
| `0x7E46` / `0x7E47` | more / less brightness |
| `0x7E48` / `0x7E49` | faster / slower |
| `0x7E4D` | LEDs on or off |
| `0x7E4E` | lock or unlock the Windows key |
| `0x7E4F` | restart the keyboard |
| `0x7E50` to `0x7E5F` | macro 0 to macro 15 |

With several Fn keys held, the highest layer wins. A position that is an Fn key on layer 0
is that Fn key on every layer.

The app should always leave one Fn key in the keymap. If the person gets stuck, plugging
in the cable **while holding Backspace** restores the factory defaults and erases the
saved settings, keys, colors and macros.

## Region 2: one color per key (306 bytes)

```
offset = (row * 17 + column) * 3      bytes: R, G, B
```

The colors show when the effect is 4. To change one LED, write 3 bytes.

## Region 3: macros (480 bytes for all 16)

Each step takes 2 bytes. A single `0` ends the macro. Macro 1 starts right after the `0`
of macro 0, and so on. An empty macro is just a `0`.

| Step | Meaning |
|---|---|
| `1, key` | press and hold |
| `2, key` | release |
| `3, key` | press and release |
| `4, n` | wait n x 10 ms (approximate) |
| `5, media key` | press and release a media key (`0xA8` to `0xC2`; the others are ignored) |
| `6, mode` | how the macro repeats; only counts as the first step |

`key` is a regular code (`0x04` to `0xA4`) or a modifier (`0xE0` to `0xE7`). At most 8 keys
can be held at once. Anything still held is released at the end.

| Mode | Meaning |
|---|---|
| 0 (or no mode step, or an unknown mode) | once |
| 1 | repeats while the key is held; stops at once when released |
| 2 | repeats until the same key or any other macro key is pressed |

One macro plays at a time. Every macro also stops when the PC resets the USB, when the
switch goes to wireless, on RESET and on WRITE to region 1 or 3. A macro that stops
releases everything it was holding.

Example, macro 0 = Ctrl+C and macro 1 = "oi":

```
01 E0  03 06  02 E0  00      macro 0
03 12  03 0C  00             macro 1
```

Example of volume up while the key is held: `06 01  05 A9  00`.

When changing macros, write the whole region and only then send SAVE.

## Live colors (as SignalRGB does)

Report `8` sends the whole keyboard at once: 306 bytes after the id. Each row has 17
greens, 17 reds and 17 blues, **in that order**. The limit is about 12 frames per second.
About 4 seconds after the last frame, the lights go **dark and stay dark**, like other RGB
devices (in protocol 1 the keyboard showed its own effect again). They come back with new
frames, a Fn light key, a WRITE to region 0, or a restart. For about 1 second after power
up, frames are ignored (18 seconds in protocol 1).

On Windows this report appears as another HID device of the same keyboard: usage page
`0xFF00`, usage `0x02`. The app and SignalRGB should not send colors at the same time.

## Where it is in the code

| File | Content |
|---|---|
| `src/keyboards/redragon-k552/app.c`, `app.h` | commands, regions and macros |
| `src/keyboards/redragon-k552/kbdef.h` | custom codes (add new ones only at the end) |
| `src/platform/sh68f90a/flash.c`, `flash.h` | permanent storage |
| `src/keyboards/redragon-k552/layouts/default/indicators.c` | light effects |
