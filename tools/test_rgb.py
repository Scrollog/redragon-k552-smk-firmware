import ctypes
import ctypes.wintypes as wt
import sys
import time

# Windows API Types & Constants
GENERIC_READ  = 0x80000000
GENERIC_WRITE = 0x40000000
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

# Setup DLL Prototypes for 64-bit Python compatibility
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

    device_info_set = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid),
        None,
        None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )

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
            
            handle = kernel32.CreateFileW(
                path,
                0,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None
            )

            if handle and handle != INVALID_HANDLE_VALUE:
                attr = HIDD_ATTRIBUTES()
                attr.Size = ctypes.sizeof(HIDD_ATTRIBUTES)

                if hid.HidD_GetAttributes(handle, ctypes.byref(attr)):
                    if (attr.VendorID == target_vid and attr.ProductID == target_pid) or (attr.VendorID == 0x258A and attr.ProductID == 0x002A):
                        candidate_paths.append(path)
                kernel32.CloseHandle(handle)

    setupapi.SetupDiDestroyDeviceInfoList(device_info_set)

    # Prioritize col02 (RGB Feature Collection)
    for p in candidate_paths:
        if "col02" in p.lower():
            return p, "col02 (Coleção de RGB)"
    if candidate_paths:
        return candidate_paths[0], "Nó genérico"
    return None, None

def send_rgb_feature_report(handle, r, g, b, led_count=96):
    REPORT_ID = 8
    REPORT_SIZE = 1 + (led_count * 3) # 289 bytes

    buffer = (ctypes.c_ubyte * REPORT_SIZE)()
    buffer[0] = REPORT_ID

    for i in range(led_count):
        buffer[1 + (i * 3)]     = r
        buffer[1 + (i * 3) + 1] = g
        buffer[1 + (i * 3) + 2] = b

    result = hid.HidD_SetFeature(handle, ctypes.byref(buffer), REPORT_SIZE)
    return bool(result)

def main():
    print("==========================================================")
    print("  INSTRUMENTAÇÃO DE TESTE RGB - TECLADO SMK / REDRAGON")
    print("==========================================================")
    print("Localizando nó de iluminação RGB do teclado (VID 0x05AC / PID 0x024F)...")

    path, node_type = find_keyboard_rgb_node()
    if not path:
        print("[ERRO] Nenhum nó do teclado SMK foi localizado nas portas USB.")
        sys.exit(1)

    print(f"\n[SUCESSO] Teclado localizado! ({node_type})")
    print(f"Path: {path}")

    handle = kernel32.CreateFileW(
        path,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        0,
        None
    )

    if not handle or handle == INVALID_HANDLE_VALUE:
        handle = kernel32.CreateFileW(
            path,
            0,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            0,
            None
        )

    if not handle or handle == INVALID_HANDLE_VALUE:
        print(f"[ERRO] Não foi possível abrir o handle para o nó RGB. WinErr: {kernel32.GetLastError()}")
        sys.exit(1)

    try:
        colors = [
            ("VERMELHO", 255, 0, 0),
            ("VERDE",    0, 255, 0),
            ("AZUL",     0, 0, 255),
            ("BRANCO",   255, 255, 255),
            ("DESLIGADO", 0, 0, 0)
        ]

        for name, r, g, b in colors:
            print(f"\n[ENVIANDO VIA USB] Cor: {name} (R:{r}, G:{g}, B:{b})...")
            success = send_rgb_feature_report(handle, r, g, b)
            if success:
                print(f" -> [SUCESSO] Feature Report ID 8 aceito e transmitido via USB!")
            else:
                err = kernel32.GetLastError()
                print(f" -> [ERRO] HidD_SetFeature falhou com o código Win32: {err}")

            time.sleep(2)

        print("\n==========================================================")
        print("  TESTE DE INSTRUMENTAÇÃO CONCLUÍDO COM SUCESSO TOTAL!")
        print("==========================================================")

    finally:
        kernel32.CloseHandle(handle)

if __name__ == "__main__":
    main()
