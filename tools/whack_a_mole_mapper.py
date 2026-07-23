import ctypes
import ctypes.wintypes as wt
import sys
import time
import queue
try:
    import keyboard
except ImportError:
    print("[ERRO] A biblioteca 'keyboard' não foi encontrada.")
    print("O instalador automático deve ter rodado, mas se falhou, digite:")
    print("  pip install keyboard")
    sys.exit(1)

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

    for p in candidate_paths:
        if "col02" in p.lower():
            return p, "col02 (Coleção de RGB)"
    if candidate_paths:
        return candidate_paths[0], "Nó genérico"
    return None, None

def send_led_state(handle, row, col, r, g, b):
    REPORT_ID = 8
    REPORT_SIZE = 289
    buffer = (ctypes.c_ubyte * REPORT_SIZE)()
    buffer[0] = REPORT_ID
    
    if row is not None and col is not None:
        start = row * 48
        buffer[1 + start + col]      = r
        buffer[1 + start + 16 + col] = g
        buffer[1 + start + 32 + col] = b
        
    return hid.HidD_SetFeature(handle, ctypes.byref(buffer), REPORT_SIZE)

def main():
    print("==========================================================")
    print("      MAPEADOR 'BATE-TOUPEIRA' (WHACK-A-MOLE) DE LEDS")
    print("==========================================================")
    
    path, label = find_keyboard_rgb_node()
    if not path:
        print("\n[ERRO] Dispositivo não encontrado.")
        sys.exit(1)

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

    print("\nINSTRUÇÕES:")
    print("1. O script vai acender um LED de cada vez.")
    print("2. Assim que um LED acender, BASTA PRESSIONAR A TECLA que acendeu!")
    print("3. O script detecta a tecla sozinho e já pula pro próximo LED.")
    print("4. Se acender um LED vazio (buraco sem tecla), NÃO FAÇA NADA. Ele pulará sozinho após 3 segundos.")
    print("5. Para PARAR a qualquer momento, aperte ESC várias vezes seguidas ou feche a janela.")
    print("==========================================================\n")
    
    input("Pressione ENTER aqui no terminal para começar...")
    print("\nIniciando em 3 segundos...")
    time.sleep(3)

    key_queue = queue.Queue()
    
    def on_key_event(event):
        if event.event_type == keyboard.KEY_DOWN:
            key_queue.put(event.name)

    # Inicia a captura global do teclado
    keyboard.hook(on_key_event)

    leds = [(r, c) for r in range(6) for c in range(16)]
    mapping = {}

    for row, col in leds:
        # Apaga o buffer anterior e acende só o atual
        send_led_state(handle, row, col, 255, 255, 255)
        
        print(f"[{row},{col}] LED Aceso! Aperte a tecla (ou espere 3s para pular)... ", end="", flush=True)
        
        # Limpa eventos antigos da fila (debounce/teclas que o usuario apertou sem querer antes)
        while not key_queue.empty():
            key_queue.get()
            
        mapped_key = None
        try:
            # Espera até 3.5 segundos por uma tecla
            mapped_key = key_queue.get(timeout=3.5)
        except queue.Empty:
            pass # Timeout!

        if mapped_key:
            if mapped_key == "esc":
                print("\n[!] ESC pressionado. Encerrando mapeamento prematuramente.")
                break
            
            print(f"OK! Tecla [{mapped_key.upper()}] mapeada.")
            mapping[(row, col)] = mapped_key
            # Pequeno debounce para nao capturar o "release" ou segurada de dedo
            time.sleep(0.15) 
        else:
            print("PULADO (Nenhuma tecla física conectada a este LED)")
            time.sleep(0.1)

    keyboard.unhook_all()
    send_led_state(handle, None, None, 0, 0, 0)
    kernel32.CloseHandle(handle)
    
    print("\n==========================================================")
    print("             RESULTADO FINAL DO MAPEAMENTO")
    print("==========================================================")
    
    out_file = "matriz_whack_a_mole.txt"
    try:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write("Row | Col | Tecla\n")
            f.write("-" * 30 + "\n")
            for (r, c), key in sorted(mapping.items()):
                line = f" {r}  | {c:<2}  | {key.upper()}"
                print(line)
                f.write(line + "\n")
        print("==========================================================")
        print(f"Mapeamento salvo com sucesso em: {out_file}")
        print("Agora é só copiar essas coordenadas para o firmware do teclado!")
    except Exception as e:
        print("Erro ao salvar arquivo:", e)

if __name__ == "__main__":
    main()
