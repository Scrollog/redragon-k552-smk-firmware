#!/usr/bin/env python3
import sys
import time
import hid

VENDOR_ID = 0x1209
PRODUCT_ID = 0x5552

def find_device():
    print(f"Procurando teclado no modo diagnóstico (VID:0x{VENDOR_ID:04x} PID:0x{PRODUCT_ID:04x})...")
    devices = hid.enumerate(VENDOR_ID, PRODUCT_ID)
    if not devices:
        print("ERRO: Teclado não encontrado. Grave o firmware probe primeiro!")
        sys.exit(1)
    
    for d in devices:
        if d['interface_number'] == 1:
            try:
                h = hid.device()
                h.open_path(d['path'])
                print("Teclado pronto para diagnóstico preciso!\n")
                return h
            except Exception:
                pass
    
    h = hid.device()
    h.open_path(devices[0]['path'])
    return h

def set_pin_state(dev, port, bit, state):
    # state 0 = LOW (GND), 1 = HIGH (5V), 2 = RESET ALL
    mask = 1 << bit
    buf = [0x08, port, mask, state] + [0] * 285
    try:
        dev.send_feature_report(buf)
    except Exception:
        try:
            dev.write(buf)
        except Exception:
            pass

def main():
    dev = find_device()
    
    # Candidate MCU pins (Ports 0, 1, 4, 5, 6)
    pins = []
    for port in [0, 1, 4, 5, 6]:
        for bit in range(8):
            pins.append((f"P{port}.{bit}", port, bit))

    print("==========================================================================")
    print("        FERRAMENTA DE PRECISÃO INTERATIVA DE PINOS (SH68F90A)")
    print("==========================================================================")
    print("Comandos do Teclado (digite no terminal):")
    print("  [n] -> Próximo Pino")
    print("  [p] -> Pino Anterior")
    print("  [1] -> Testar Pino em GND (Active-LOW)")
    print("  [2] -> Testar Pino em 5V  (Active-HIGH)")
    print("  [0] -> Desligar Pino")
    print("  [s] -> Salvar nome para este pino (ex: 'Linha F1-F12 Verde')")
    print("  [q] -> Sair")
    print("==========================================================================\n")

    idx = 0
    saved_map = {}

    while True:
        name, port, bit = pins[idx]
        print(f"\n---> [PINO {idx+1}/{len(pins)}]: {name} (Port {port}, Bit {bit})")
        cmd = input("Ação [n=Próximo, p=Anterior, 1=GND, 2=5V, s=Salvar, q=Sair]: ").strip().lower()

        if cmd == 'n' or cmd == '':
            set_pin_state(dev, 0, 0, 2) # Off
            idx = (idx + 1) % len(pins)
        elif cmd == 'p':
            set_pin_state(dev, 0, 0, 2) # Off
            idx = (idx - 1) % len(pins)
        elif cmd == '1':
            print(f"  Driving {name} LOW (0V / GND)...")
            set_pin_state(dev, port, bit, 0)
        elif cmd == '2':
            print(f"  Driving {name} HIGH (5V)...")
            set_pin_state(dev, port, bit, 1)
        elif cmd == '0':
            print(f"  Turning {name} OFF...")
            set_pin_state(dev, 0, 0, 2)
        elif cmd == 's':
            label = input(f"Digite o nome da função que acendeu para [{name}]: ").strip()
            if label:
                saved_map[name] = label
                print(f"  Mapeado com sucesso: {name} ===> {label}")
        elif cmd == 'q':
            set_pin_state(dev, 0, 0, 2)
            break

    dev.close()
    
    print("\n==========================================================")
    print("             RESULTADO FINAL DO MAPEAMENTO")
    print("==========================================================")
    for p, l in saved_map.items():
        print(f"  {p:<12} ===> {l}")
    print("==========================================================\n")

if __name__ == "__main__":
    main()
