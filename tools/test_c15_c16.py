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

def find_k552_device(target_vid=0x1209, target_pid=0x5552):
    hid_guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))
    device_info_set = setupapi.SetupDiGetClassDevsW(ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not device_info_set or device_info_set == INVALID_HANDLE_VALUE:
        return None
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
            return p
    return candidate_paths[0] if candidate_paths else None

def open_device(path):
    return kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)

def send_raw(handle, data):
    REPORT_SIZE = 307
    buf = (ctypes.c_ubyte * REPORT_SIZE)()
    buf[0] = 8
    for i, v in enumerate(data[:306]):
        buf[1 + i] = v
    return bool(hid.HidD_SetFeature(handle, ctypes.byref(buf), REPORT_SIZE))

def make_test_frame(ch):
    data = [0] * 306
    # Vamos acender APENAS as colunas 15 e 16 em todas as fileiras (linhas 0, 1, 2 e 5)
    for row in [0, 1, 2, 5]:
        base = row * 51
        for col in [15, 16]:
            if ch == 'R':
                data[base + 17 + col] = 255 # Pino de hardware do Vermelho
            elif ch == 'G':
                data[base + 0 + col] = 255  # Pino de hardware do Verde
            elif ch == 'B':
                data[base + 34 + col] = 255 # Pino de hardware do Azul
    return data

def main():
    print("=" * 60)
    print("  TESTE DE CRUZAMENTO DE PINOS (COLUNAS 15 E 16) - K552  ")
    print("=" * 60)
    
    path = find_k552_device()
    if not path:
        print("Erro: Teclado nao encontrado.")
        return
        
    handle = open_device(path)
    if not handle:
        print("Erro: Nao foi possivel abrir o dispositivo. Feche o SignalRGB primeiro!")
        return

    print("\nDesligando todo o teclado para o teste...")
    send_raw(handle, [0]*306)
    time.sleep(1)

    print("\n--- TESTE 1: PINO DE HARDWARE VERMELHO ---")
    print("O script esta mandando 255 apenas para a Trilha Vermelha nas ultimas teclas (PgUp, PgDn, Pause).")
    data = make_test_frame('R')
    send_raw(handle, data)
    resp = input("-> Que cor VOCE ENXERGA nas teclas da penultima coluna (15)? e na ultima (16)? ")

    print("\n--- TESTE 2: PINO DE HARDWARE VERDE ---")
    print("O script esta mandando 255 apenas para a Trilha Verde nas ultimas teclas.")
    data = make_test_frame('G')
    send_raw(handle, data)
    resp = input("-> Que cor VOCE ENXERGA nas teclas da penultima coluna (15)? e na ultima (16)? ")

    print("\n--- TESTE 3: PINO DE HARDWARE AZUL ---")
    print("O script esta mandando 255 apenas para a Trilha Azul nas ultimas teclas.")
    data = make_test_frame('B')
    send_raw(handle, data)
    resp = input("-> Que cor VOCE ENXERGA nas teclas da penultima coluna (15)? e na ultima (16)? ")

    print("\nDesligando teclado. Obrigado!")
    send_raw(handle, [0]*306)
    kernel32.CloseHandle(handle)

if __name__ == "__main__":
    main()
