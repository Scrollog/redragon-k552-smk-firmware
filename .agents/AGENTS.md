# Project Rules & Hardware Memory

## Redragon K552 & SinoWealth SH68F90A Flashing Rules

1. **Flashing Command**: Always use `sinodude.exe` via Arduino on `COM4` for flashing the Redragon K552:
   ```powershell
   & "C:\caminho\sinodude\bin\sinodude.exe" erase -c sinodude-serial -p sh68f90a --port COM4
   & "C:\caminho\sinodude\bin\sinodude.exe" write -c sinodude-serial -p sh68f90a --port COM4 --customer_option "A4E063C00F000088" "C:\caminho\smk\build\redragon-k552_default_smk.hex"
   ```

2. **Code Options**: The MCU **MUST** be flashed with `--customer_option "A4E063C00F000088"` (NuPhy Air60 code options). Without these specific code options (which configure dual 24MHz/128KHz internal RC oscillator, maximum LED sink current 380mA/50mA, and proper ISP pin boot checking), the USB controller will not enumerate in Windows.

3. **Compilation**: Build hex output using:
   ```powershell
   ninja -C build redragon-k552_default_smk.hex
   ```
