# Project Rules & Hardware Memory

Full Redragon K552 notes: `docs/keyboards/redragon-k552.md`. App protocol:
`docs/keyboards/redragon-k552-app.md`.

## Redragon K552 & SinoWealth SH68F90A

1. **Flashing**: use `sinodude` with an Arduino running `sinodude-serial`. Ask before
   erasing or writing the chip, and read the chip first. Always pass the code options:
   ```powershell
   sinodude write -c sinodude-serial -p sh68f90a --port COM5 --customer_option "A4E063C00F000088" build_redragon-k552/redragon-k552_default_smk.hex
   ```
2. **Code options**: without `A4E063C00F000088` the USB controller does not enumerate.
3. **Verify errors**: the reader sometimes returns 5 to 35 wrong bytes. Judge a write by
   several reads, not by one.
4. **Build**: `python tools/build_windows.py` (Python + SDCC only).
5. **Test**: `python tools/emulador_k552/test_fn_app.py` and `test_leds.py`.
6. **Memory**: internal RAM is full, so put new variables in `__xdata`. Code called from
   interrupts must not use the compiler overlay area.
7. **Custom keycodes** in `kbdef.h`: add new ones only at the end, since apps save the
   numbers in flash.
