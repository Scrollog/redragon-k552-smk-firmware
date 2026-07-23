import ctypes
import ctypes.wintypes as wt
import sys
import time

GENERIC_READ  = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ  = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010

class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("InterfaceClassGuid", GUID),
                ("Flags", ctypes.c_ulong), ("Reserved", ctypes.c_void_p)]

class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("DevicePath", ctypes.c_wchar * 260)]

class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_ulong), ("VendorID", ctypes.c_ushort),
                ("ProductID", ctypes.c_ushort), ("VersionNumber", ctypes.c_ushort)]

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32

hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
hid.HidD_GetHidGuid.restype = None
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), ctypes.c_wchar_p, ctypes.c_void_p, wt.DWORD]
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiEnumDeviceInterfaces.restype = wt.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W), wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.restype = wt.BOOL
hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetAttributes.restype = wt.BOOL
hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
hid.HidD_SetFeature.restype = wt.BOOL
kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p]
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = wt.BOOL

def find_keyboard_rgb_node(target_vid=0x1209, target_pid=0x5552):
    hid_guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))
    device_info_set = setupapi.SetupDiGetClassDevsW(ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not device_info_set or device_info_set == INVALID_HANDLE_VALUE:
        return None, None
    dev_interface_data = SP_DEVICE_INTERFACE_DATA()
    dev_interface_data.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
    index = 0
    candidate_paths = []
    while setupapi.SetupDiEnumDeviceInterfaces(device_info_set, None, ctypes.byref(hid_guid), index, ctypes.byref(dev_interface_data)):
        index += 1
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
    for p in candidate_paths:
        if "col02" in p.lower():
            return p, "col02"
    return (candidate_paths[0], "generic") if candidate_paths else (None, None)

def open_handle(path):
    return kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)

def send_raw(handle, data_288):
    """Send 288-byte RGB data (no report ID) to the keyboard."""
    REPORT_SIZE = 289
    buf = (ctypes.c_ubyte * REPORT_SIZE)()
    buf[0] = 8  # Report ID
    for i, v in enumerate(data_288[:288]):
        buf[1 + i] = v
    return bool(hid.HidD_SetFeature(handle, ctypes.byref(buf), REPORT_SIZE))

def make_frame(row, channel, value=255, num_rows=6, num_cols=16):
    """
    K552 HID report layout per row (48 bytes):
      bytes 0..15   = Green
      bytes 16..31  = Red
      bytes 32..47  = Blue
    channel: 0=Red, 1=Green, 2=Blue
    """
    data = [0] * 288
    channel_offsets = {0: 16, 1: 0, 2: 32}  # R, G, B
    start = row * 48 + channel_offsets[channel]
    for col in range(num_cols):
        data[start + col] = value
    return data

def all_off(handle):
    send_raw(handle, [0] * 288)

def main():
    print("=" * 60)
    print("  DIAGNÓSTICO DE CATODOS RGB — K552 TKL")
    print("  Testa UMA fileira, UMA cor por vez")
    print("=" * 60)

    path, label = find_keyboard_rgb_node()
    if not path:
        print("[ERRO] Teclado não encontrado!")
        sys.exit(1)
    print(f"[OK] Teclado encontrado ({label})\n")

    handle = open_handle(path)
    if not handle or handle == INVALID_HANDLE_VALUE:
        print("[ERRO] Não foi possível abrir o handle HID.")
        sys.exit(1)

    color_names = ["Vermelho (R)", "Verde (G)", "Azul (B)"]
    row_names   = [
        "Fileira 0 — F1..F12 (topo)",
        "Fileira 1 — 1..0 Números",
        "Fileira 2 — QWERTY",
        "Fileira 3 — ASDF",
        "Fileira 4 — ZXCV / Shift",
        "Fileira 5 — Espaço (baixo)",
    ]

    print("Comandos:")
    print("  Enter     -> próximo teste")
    print("  'q'       -> sair\n")

    tests = []
    for row in range(6):
        for ch in range(3):
            tests.append((row, ch))

    for (row, ch) in tests:
        all_off(handle)
        time.sleep(0.05)
        data = make_frame(row, ch)
        ok = send_raw(handle, data)
        label_str = f"{row_names[row]} | {color_names[ch]}"
        status = "OK" if ok else "FALHA"
        print(f"[{status}] Acendendo: {label_str}")
        print(f"       Qual fileira física acendeu e com qual cor?")
        resp = input("       > ").strip().lower()
        if resp == 'q':
            break

    all_off(handle)
    kernel32.CloseHandle(handle)
    print("\nDiagnóstico encerrado.")

if __name__ == "__main__":
    main()
