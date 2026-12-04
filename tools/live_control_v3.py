import ctypes
import ctypes.wintypes as wt
import sys
import time

# Windows API Types & Constants
FILE_SHARE_READ  = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8)
    ]

class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("InterfaceClassGuid", GUID),
        ("Flags", ctypes.c_ulong),
        ("Reserved", ctypes.c_void_p)
    ]

class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("DevicePath", ctypes.c_wchar * 260)
    ]

class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_ulong),
        ("VendorID", ctypes.c_ushort),
        ("ProductID", ctypes.c_ushort),
        ("VersionNumber", ctypes.c_ushort)
    ]

# Setup APIs
setupapi = ctypes.windll.setupapi
kernel32 = ctypes.windll.kernel32
hid = ctypes.windll.hid

def find_keyboard_rgb_node(target_vid=0x1209, target_pid=0x5552):
    hid_guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))

    device_info_set = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )

    if device_info_set == ctypes.c_void_p(-1).value:
        return None

    dev_interface_data = SP_DEVICE_INTERFACE_DATA()
    dev_interface_data.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)

    candidate_paths = []
    idx = 0
    while setupapi.SetupDiEnumDeviceInterfaces(device_info_set, None, ctypes.byref(hid_guid), idx, ctypes.byref(dev_interface_data)):
        idx += 1
        detail_data = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
        detail_data.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 5

        if setupapi.SetupDiGetDeviceInterfaceDetailW(device_info_set, ctypes.byref(dev_interface_data), ctypes.byref(detail_data), ctypes.sizeof(detail_data), None, None):
            path = detail_data.DevicePath
            handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
            if handle and handle != INVALID_HANDLE_VALUE:
                attr = HIDD_ATTRIBUTES()
                attr.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
                if hid.HidD_GetAttributes(handle, ctypes.byref(attr)):
                    if attr.VendorID == target_vid and attr.ProductID == target_pid:
                        candidate_paths.append(path)
                kernel32.CloseHandle(handle)

    setupapi.SetupDiDestroyDeviceInfoList(device_info_set)

    # Prioritize col02 which is the RGB collection
    for p in candidate_paths:
        if "col02" in p.lower():
            return p
    if candidate_paths:
        return candidate_paths[0]
    return None

def send_frame(path, frame_bytes):
    handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if not handle or handle == INVALID_HANDLE_VALUE:
        print("  [Error] Failed to open the device handle.")
        return False
        
    REPORT_ID = 8
    REPORT_SIZE = 1 + 288
    buffer = (ctypes.c_ubyte * REPORT_SIZE)()
    buffer[0] = REPORT_ID
    for i, b in enumerate(frame_bytes):
        buffer[1 + i] = b

    success = hid.HidD_SetFeature(handle, ctypes.byref(buffer), REPORT_SIZE)
    kernel32.CloseHandle(handle)
    
    if success:
        print(f"  [HID SetFeature]: sent 289 bytes via win32api!")
        return True
    else:
        print("  [Error] Failed to send the packet!")
        return False

def main():
    print("Looking for the SMK USB HID keyboard (native)...")
    path = find_keyboard_rgb_node()
    if not path:
        print("ERROR: Keyboard not found!")
        sys.exit(1)
        
    print(f"  -> Connected!\n  Path: {path}\n")
    print("==========================================================================")
    print("       REAL-TIME LIGHTING CONTROL WITH PYTHON (V3)")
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
            send_frame(path, [0] * 288)
            break
        elif cmd == 'off':
            send_frame(path, [0] * 288)
            print("  All LEDs off.")
        elif cmd == 'all':
            send_frame(path, [255] * 288)
            print("  Sending FULL WHITE to all 6 rows x 16 columns...")
        elif cmd.startswith('r') and cmd[1:].isdigit():
            row_idx = int(cmd[1:])
            if 0 <= row_idx <= 5:
                start_byte = row_idx * 48
                for col in range(16):
                    frame[start_byte + col] = 255 # Green 100%
                send_frame(path, frame)
                print(f"  Lighting GREEN channel of ROW {row_idx} (bytes {start_byte} a {start_byte+15})...")
        elif cmd.startswith('c') and cmd[1:].isdigit():
            col_idx = int(cmd[1:])
            if 0 <= col_idx <= 15:
                for row in range(6):
                    base = row * 48 + col_idx
                    frame[base + 16] = 255 # Red channel
                send_frame(path, frame)
                print(f"  Lighting RED channel of COLUMN {col_idx} on all rows...")

if __name__ == "__main__":
    main()
