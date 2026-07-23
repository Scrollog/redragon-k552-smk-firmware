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
    print("  INSTRUMENTAÇÃO DE TESTE RGB - TECLADO SMK / REDRAGON (v4)")
    print("==========================================================")
    print("Localizando nó de iluminação RGB do teclado (VID 0x1209 / PID 0x5552)...")

    path, label = find_keyboard_rgb_node()
    if not path:
        print("\n[ERRO] Dispositivo não encontrado. Grave o firmware primeiro e reconecte o cabo!")
        sys.exit(1)

    print(f"\n[SUCESSO] Teclado localizado! ({label})")
    print(f"Path: {path}\n")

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
        print("[ERRO] Falha ao abrir o handle do dispositivo.")
        sys.exit(1)
        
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
    print("==========================================================\n")

    while True:
        try:
            cmd = input("Digite o comando: ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            break
            
        if cmd == 'q':
            break

        REPORT_ID = 8
        REPORT_SIZE = 289
        buffer = (ctypes.c_ubyte * REPORT_SIZE)()
        buffer[0] = REPORT_ID

        if cmd == 'all':
            for i in range(288): buffer[i+1] = 255
            print("  Enviando BRANCO TOTAL...")
        elif cmd.startswith('r') and cmd[1:].isdigit():
            row = int(cmd[1:])
            if 0 <= row <= 5:
                start = 1 + row * 48
                for col in range(16):
                    buffer[start + 16 + col] = 255 # Green
                print(f"  Acendendo VERDE na LINHA {row}...")
        elif cmd.startswith('c') and cmd[1:].isdigit():
            col = int(cmd[1:])
            if 0 <= col <= 15:
                for row in range(6):
                    buffer[1 + row * 48 + col] = 255 # Red
                print(f"  Acendendo VERMELHO na COLUNA {col}...")
        elif cmd == 'off':
            print("  Apagando todos os LEDs...")

        if hid.HidD_SetFeature(handle, ctypes.byref(buffer), REPORT_SIZE):
            print("  -> [SUCESSO] Pacote USB enviado!")
        else:
            print("  -> [ERRO] O Windows bloqueou o envio ou o teclado não aceitou.")

    kernel32.CloseHandle(handle)

if __name__ == "__main__":
    main()
