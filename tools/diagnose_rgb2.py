"""
Teste focado nos catodos não confirmados do K552.
Envia dados diretamente para pinos via HID, ativando
um catodo específico por vez baseado no mapeamento bruto.

Catodos confirmados:
  P6_0 = F-keys, Red
  P0_4 = Numbers, Red
  P0_3 = Numbers, Blue
  P6_1 = QWERTY, Red
  P6_7 = QWERTY, Green
  P6_6 = QWERTY, Blue
  P0_2 = ASDF, Green
  P5_7 = ASDF, Blue
  P6_2 = ASDF or ZXCV, Red (ambiguo)
  P6_3 = ZXCV, Red
  P4_5 = ZXCV, Green
  P4_6 = ZXCV, Blue
  P4_4 = Space, Blue
  P4_3 = Space, Green

Não confirmados (NÃO estão no led_enable_sink atual!):
  P6_5 = ???
  Falta: F-keys Green, F-keys Blue, Numbers Green, Space Red
"""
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

def send_raw(handle, data_288):
    REPORT_SIZE = 289
    buf = (ctypes.c_ubyte * REPORT_SIZE)()
    buf[0] = 8
    for i, v in enumerate(data_288[:288]):
        buf[1 + i] = v
    return bool(hid.HidD_SetFeature(handle, ctypes.byref(buf), REPORT_SIZE))

def make_frame(row, channel, value=255, num_rows=6, num_cols=16):
    """channel: 0=Red, 1=Green, 2=Blue"""
    data = [0] * 288
    channel_offsets = {0: 16, 1: 0, 2: 32}
    start = row * 48 + channel_offsets[channel]
    for col in range(num_cols):
        data[start + col] = value
    return data

def all_off(handle):
    send_raw(handle, [0] * 288)

def main():
    print("=" * 60)
    print("  TESTE FOCADO — catodos desconhecidos K552")
    print("=" * 60)
    print()
    print("CONFIRMADOS (referência):")
    print("  P6_0 = Fileira F-keys (1), VERMELHO")
    print("  P0_4 = Fileira Números (2), VERMELHO")
    print("  P0_3 = Fileira Números (2), AZUL")
    print("  P6_7 = Fileira QWERTY (3), VERDE")
    print("  P6_1 = Fileira QWERTY (3), VERMELHO")
    print("  P6_6 = Fileira QWERTY (3), AZUL")
    print("  P0_2 = Fileira ASDF (4), VERDE")
    print("  P5_7 = Fileira ASDF (4), AZUL")
    print("  P6_3 = Fileira ZXCV (5), VERMELHO")
    print("  P4_5 = Fileira ZXCV (5), VERDE")
    print("  P4_6 = Fileira ZXCV (5), AZUL")
    print("  P4_3 = Fileira Espaço (6), VERDE")
    print("  P4_4 = Fileira Espaço (6), AZUL")
    print()
    print("FALTAM: F-keys Verde+Azul, Números Verde, ASDF Vermelho, Espaço Vermelho")
    print()

    path, label = find_keyboard_rgb_node()
    if not path:
        print("[ERRO] Teclado não encontrado!")
        sys.exit(1)
    print(f"[OK] Teclado encontrado ({label})\n")

    handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if not handle or handle == INVALID_HANDLE_VALUE:
        print("[ERRO] Não foi possível abrir o handle HID.")
        sys.exit(1)

    # Teste: usar slots não-utilizados do framebuffer para ativar pinos
    # O firmware usa led_fb[row][color] → led_enable_sink(row, color) → pin
    #
    # Agora nós queremos testar:
    # Slot (row=4, Green): ativa P6_4 (apagado - confirmado não conectado)
    # Slot (row=5, R/G/B): ativa P1_1/P1_2/P1_3 (apagado)
    #
    # Mas se esses slots já retornaram apagado, os catodos reais estão em OUTROS SLOTS
    # que ainda não descobrimos. Vamos testar combinações diferentes.
    #
    # A hipótese: o firmwre current tem 6 rows no led_scan, mas talvez o NuPhy
    # Air60 (que usa led_cx2 e led_cy2) tem uma configuração de 2 zonas.
    #
    # Estrategia: enviar branco TOTAL em apenas 1 canal por vez, usando o script de
    # catodo direto. Mas agora vamos testar a hipótese de P6_5 e outros pinos.

    print("Vamos testar quais pinos ainda não foram mapeados.")
    print("Para cada teste, diga qual fileira e cor físicas acenderam,")
    print("ou 'apagado' se nada acendeu.")
    print()
    print("Comandos: Enter = próximo, 'q' = sair\n")

    tests = [
        # Testar row=2, Green (ativa P6_2) - que row é fisicamente?
        (2, 1, "row2-G → P6_2 (ambíguo: fileira 4 ou 5, vermelho?)"),
        # Testar row=4, Green (ativa P6_4) - retornou apagado antes
        (4, 1, "row4-G → P6_4 (retornou apagado antes - confirmar)"),
    ]

    for (row, ch, descr) in tests:
        all_off(handle)
        time.sleep(0.05)
        data = make_frame(row, ch)
        ok = send_raw(handle, data)
        print(f"[{'OK' if ok else 'FALHA'}] {descr}")
        print("       Qual fileira e cor acendeu?")
        resp = input("       > ").strip().lower()
        if resp == 'q':
            break

    print()
    print("=" * 60)
    print("Agora vamos verificar a fileira 1 (F-keys) completa.")
    print("Isso confirma qual slot do framebuffer = F-keys.")
    print()
    print("Ao acender 'row2, Blue' deve acender: Fileira 1 F-keys, VERMELHO (P6_0)")
    print("Mas precisamos encontrar: F-keys VERDE e AZUL")
    print()
    print("HIPÓTESE: F-keys usa 3 slots do framebuffer espalhados.")
    print("Baseado no padrão, pode ser row4-G (P6_5?) e row5-algo")
    print()

    # Testar se P6_5 existe como catodo (ativar via qualquer slot livre)
    # O slot (row=4, G) ativa P6_4 = apagado. 
    # Se P6_5 é F-keys Green, precisamos encontrar qual slot o ativa.
    # P6_5 não está no led_enable_sink atual, então não podemos testá-lo com o firmware atual!
    
    print("NOTA: P6_5 não está no led_enable_sink do firmware atual.")
    print("Para testar P6_5, precisamos recompilar com P6_5 em algum slot.")
    print()
    print("Próxima ação: recompilar firmware com P6_5 em row5-R e testar.")

    all_off(handle)
    kernel32.CloseHandle(handle)
    print("\nDiagnóstico encerrado.")

if __name__ == "__main__":
    main()
