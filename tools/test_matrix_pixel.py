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
    REPORT_SIZE = 307
    buf = (ctypes.c_ubyte * REPORT_SIZE)()
    buf[0] = 8
    for i, v in enumerate(data_288[:306]):
        buf[1 + i] = v
    return bool(hid.HidD_SetFeature(handle, ctypes.byref(buf), REPORT_SIZE))

def make_pixel_frame(row, col, r=255, g=255, b=255):
    """
    K552 HID report layout per row (51 bytes):
      bytes 0..16   = Green
      bytes 17..33  = Red
      bytes 34..50  = Blue
    """
    data = [0] * 306
    base = row * 51
    data[base + 0 + col] = g
    data[base + 17 + col] = r
    data[base + 34 + col] = b
    return data

def all_off(handle):
    send_raw(handle, [0] * 306)

def main():
    print("=" * 60)
    print("  TESTE PIXEL POR PIXEL (COLUNA POR COLUNA) - K552 TKL")
    print("=" * 60)

    path, label = find_keyboard_rgb_node()
    if not path:
        print("[ERRO] Teclado nAo encontrado!")
        sys.exit(1)
    
    handle = open_handle(path)
    if not handle or handle == INVALID_HANDLE_VALUE:
        print("[ERRO] Falha ao abrir o HID.")
        sys.exit(1)

    all_off(handle)
    
    print("Aperte ENTER para pular para o prA3ximo pixel.")
    print("Digite 'q' e Enter para sair.\n")
    
    for row in range(6):
        for col in range(17):
            all_off(handle)
            time.sleep(0.05)
            # Acende em branco para ficar bem visA-vel
            data = make_pixel_frame(row, col, r=255, g=255, b=255)
            send_raw(handle, data)
            
            resp = input(f"AcesA3: Fileira {row}, Coluna {col} | Aperte Enter > ")
            if resp.strip().lower() == 'q':
                all_off(handle)
                kernel32.CloseHandle(handle)
                sys.exit(0)

    all_off(handle)
    kernel32.CloseHandle(handle)
    print("Fim do teste!")

if __name__ == "__main__":
    main()
