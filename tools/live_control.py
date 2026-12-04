#!/usr/bin/env python3
import sys
import time
import hid

VENDOR_ID = 0x1209
PRODUCT_ID = 0x5552

def find_keyboard():
    print(f"Looking for the SMK USB HID keyboard (VID:0x{VENDOR_ID:04x} PID:0x{PRODUCT_ID:04x})...")
    devices = hid.enumerate(VENDOR_ID, PRODUCT_ID)
    if not devices:
        print("ERROR: Keyboard not found! Check that USB is connected.")
        sys.exit(1)
    
    for d in devices:
        print(f"  Device found: {d['product_string']} | Interface: {d['interface_number']} | Usage Page: 0x{d['usage_page']:04x} | Usage: 0x{d['usage']:04x}")
        if d['usage_page'] == 0xff00:
            try:
                h = hid.device()
                h.open_path(d['path'])
                print(f"  -> Connected to the vendor interface (Page 0xFF00)!\n")
                return h
            except Exception as e:
                print(f"  Warning opening interface: {e}")
    
    # Fall back to the first interface
    h = hid.device()
    h.open_path(devices[0]['path'])
    return h

def send_frame(dev, frame_bytes):
    # Report ID 0x08 + exactly 288 payload bytes = 289 bytes in total
    report = [0x08] + list(frame_bytes) + [0] * (288 - len(frame_bytes))
    sent = False
    
    try:
        res = dev.send_feature_report(report)
        print(f"  [HID send_feature_report]: sent {res} bytes.")
        sent = True
    except Exception as e:
        print(f"  [Error send_feature_report]: {e}")
        try:
            res = dev.write(report)
            print(f"  [HID write]: sent {res} bytes.")
            sent = True
        except Exception as e2:
            print(f"  [Error write]: {e2}")
    return sent

def main():
    dev = find_keyboard()
    
    print("==========================================================================")
    print("       REAL-TIME LIGHTING CONTROL WITH PYTHON (V2)")
    print("==========================================================================")
    print("Commands:")
    print("  [r0] -> Light only ROW 0 (F1-F12) in GREEN")
    print("  [r1] -> Light only ROW 1 (Numbers) in GREEN")
    print("  [r2] -> Light only ROW 2 (QWERTY) in GREEN")
    print("  [r3] -> Light only ROW 3 (ASDF) in GREEN")
    print("  [r4] -> Light only ROW 4 (ZXCV) in GREEN")
    print("  [r5] -> Light only ROW 5 (Space) in GREEN")
    print("  [c0] -> Light only COLUMN 0 (Esc, Tab, Caps) in RED")
    print("  [all] -> Light the WHOLE KEYBOARD in WHITE")
    print("  [off] -> Turn off all LEDs")
    print("  [q]   -> Quit")
    print("==========================================================================\n")

    while True:
        try:
            cmd = input("Type the command (r0, r1, r2, r3, r4, r5, c0, all, off): ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            break

        frame = [0] * 288

        if cmd == 'q':
            send_frame(dev, [0] * 288)
            break
        elif cmd == 'off':
            send_frame(dev, [0] * 288)
            print("  All LEDs off.")
        elif cmd == 'all':
            send_frame(dev, [255] * 288)
            print("  Sending FULL WHITE to all 6 rows x 16 columns...")
        elif cmd.startswith('r') and cmd[1:].isdigit():
            row_idx = int(cmd[1:])
            if 0 <= row_idx <= 5:
                start_byte = row_idx * 48
                for col in range(16):
                    frame[start_byte + col] = 255 # Green 100%
                send_frame(dev, frame)
                print(f"  Lighting GREEN channel of ROW {row_idx} (bytes {start_byte} a {start_byte+15})...")
        elif cmd.startswith('c') and cmd[1:].isdigit():
            col_idx = int(cmd[1:])
            if 0 <= col_idx <= 15:
                for row in range(6):
                    base = row * 48 + col_idx
                    frame[base + 16] = 255 # Red channel
                send_frame(dev, frame)
                print(f"  Lighting RED channel of COLUMN {col_idx} on all rows...")

    dev.close()

if __name__ == "__main__":
    main()
