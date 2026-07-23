#!/usr/bin/env python3
import sys
import time
import hid

VENDOR_ID = 0x1209
PRODUCT_ID = 0x5552

def find_keyboard():
    print(f"Buscando teclado SMK USB HID (VID:0x{VENDOR_ID:04x} PID:0x{PRODUCT_ID:04x})...")
    devices = hid.enumerate(VENDOR_ID, PRODUCT_ID)
    if not devices:
        print("ERRO: Teclado não encontrado! Verifique se a USB está ligada.")
        sys.exit(1)
    
    for d in devices:
        print(f"  Dispositivo encontrado: {d['product_string']} | Interface: {d['interface_number']} | Usage Page: 0x{d['usage_page']:04x} | Usage: 0x{d['usage']:04x}")
        if d['usage_page'] == 0xff00:
            try:
                h = hid.device()
                h.open_path(d['path'])
                print(f"  -> Conectado com sucesso na Interface Vendor (Page 0xFF00)!\n")
                return h
            except Exception as e:
                print(f"  Aviso ao abrir interface: {e}")
    
    # Fallback para a primeira interface
    h = hid.device()
    h.open_path(devices[0]['path'])
    return h

def send_frame(dev, frame_bytes):
    # Report ID 0x08 + exatamente 288 bytes de carga útil = 289 bytes no total
    report = [0x08] + list(frame_bytes) + [0] * (288 - len(frame_bytes))
    sent = False
    
    try:
        res = dev.send_feature_report(report)
        print(f"  [HID send_feature_report]: enviado {res} bytes.")
        sent = True
    except Exception as e:
        print(f"  [Erro send_feature_report]: {e}")
        try:
            res = dev.write(report)
            print(f"  [HID write]: enviado {res} bytes.")
            sent = True
        except Exception as e2:
            print(f"  [Erro write]: {e2}")
    return sent

def main():
    dev = find_keyboard()
    
    print("==========================================================================")
    print("       INSTRUMENTAÇÃO DE ILUMINAÇÃO EM TEMPO REAL VIA PYTHON (V2)")
    print("==========================================================================")
    print("Comandos:")
    print("  [r0] -> Acender apenas a LINHA 0 (F1-F12) em VERDE")
    print("  [r1] -> Acender apenas a LINHA 1 (Números) em VERDE")
    print("  [r2] -> Acender apenas a LINHA 2 (QWERTY) em VERDE")
    print("  [r3] -> Acender apenas a LINHA 3 (ASDF) em VERDE")
    print("  [r4] -> Acender apenas a LINHA 4 (ZXCV) em VERDE")
    print("  [r5] -> Acender apenas a LINHA 5 (Espaço) em VERDE")
    print("  [c0] -> Acender apenas a COLUNA 0 (Esc, Tab, Caps) em VERMELHO")
    print("  [all] -> Acender TECLADO INTEIRO em BRANCO")
    print("  [off] -> Apagar todos os LEDs")
    print("  [q]   -> Sair")
    print("==========================================================================\n")

    while True:
        try:
            cmd = input("Digite o comando (r0, r1, r2, r3, r4, r5, c0, all, off): ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            break

        frame = [0] * 288

        if cmd == 'q':
            send_frame(dev, [0] * 288)
            break
        elif cmd == 'off':
            send_frame(dev, [0] * 288)
            print("  Todos os LEDs desligados.")
        elif cmd == 'all':
            send_frame(dev, [255] * 288)
            print("  Enviando BRANCO TOTAL para todas as 6 linhas x 16 colunas...")
        elif cmd.startswith('r') and cmd[1:].isdigit():
            row_idx = int(cmd[1:])
            if 0 <= row_idx <= 5:
                start_byte = row_idx * 48
                for col in range(16):
                    frame[start_byte + col] = 255 # Green 100%
                send_frame(dev, frame)
                print(f"  Acendendo canal VERDE da LINHA {row_idx} (bytes {start_byte} a {start_byte+15})...")
        elif cmd.startswith('c') and cmd[1:].isdigit():
            col_idx = int(cmd[1:])
            if 0 <= col_idx <= 15:
                for row in range(6):
                    base = row * 48 + col_idx
                    frame[base + 16] = 255 # Red channel
                send_frame(dev, frame)
                print(f"  Acendendo canal VERMELHO da COLUNA {col_idx} em todas as linhas...")

    dev.close()

if __name__ == "__main__":
    main()
