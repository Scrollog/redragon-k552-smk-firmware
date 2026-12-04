"""
Focused test of the unconfirmed K552 cathodes.
Sends data straight to pins over HID, enabling
one specific cathode at a time based on the raw mapping.

Confirmed cathodes:
  P6_0 = F-keys, Red
  P0_4 = Numbers, Red
  P0_3 = Numbers, Blue
  P6_1 = QWERTY, Red
  P6_7 = QWERTY, Green
  P6_6 = QWERTY, Blue
  P0_2 = ASDF, Green
  P5_7 = ASDF, Blue
  P6_2 = ASDF or ZXCV, Red (ambiguous)
  P6_3 = ZXCV, Red
  P4_5 = ZXCV, Green
  P4_6 = ZXCV, Blue
  P4_4 = Space, Blue
  P4_3 = Space, Green

Unconfirmed (NOT in the current led_enable_sink!):
  P6_5 = ???
  Missing: F-keys Green, F-keys Blue, Numbers Green, Space Red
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
    print("  FOCUSED TEST - unknown K552 cathodes")
    print("=" * 60)
    print()
    print("CONFIRMED (reference):")
    print("  P6_0 = F-keys row (1), RED")
    print("  P0_4 = Numbers row (2), RED")
    print("  P0_3 = Numbers row (2), BLUE")
    print("  P6_7 = QWERTY row (3), GREEN")
    print("  P6_1 = QWERTY row (3), RED")
    print("  P6_6 = QWERTY row (3), BLUE")
    print("  P0_2 = ASDF row (4), GREEN")
    print("  P5_7 = ASDF row (4), BLUE")
    print("  P6_3 = ZXCV row (5), RED")
    print("  P4_5 = ZXCV row (5), GREEN")
    print("  P4_6 = ZXCV row (5), BLUE")
    print("  P4_3 = Space row (6), GREEN")
    print("  P4_4 = Space row (6), BLUE")
    print()
    print("MISSING: F-keys Green+Blue, Numbers Green, ASDF Red, Space Red")
    print()

    path, label = find_keyboard_rgb_node()
    if not path:
        print("[ERROR] Keyboard not found!")
        sys.exit(1)
    print(f"[OK] Keyboard found ({label})\n")

    handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if not handle or handle == INVALID_HANDLE_VALUE:
        print("[ERROR] Could not open the HID handle.")
        sys.exit(1)

    # Test: use unused framebuffer slots to enable pins
    # The firmware uses led_fb[row][color] → led_enable_sink(row, color) → pin
    #
    # Now we want to test:
    # Slot (row=4, Green): enables P6_4 (off - confirmed not connected)
    # Slot (row=5, R/G/B): enables P1_1/P1_2/P1_3 (off)
    #
    # But if these slots already came back off, the real cathodes are in OTHER SLOTS
    # that we have not found yet. Let's test different combinations.
    #
    # Hypothesis: the current firmware has 6 rows in led_scan, but maybe the NuPhy
    # Air60 (which uses led_cx2 and led_cy2) has a 2-zone setup.
    #
    # Strategy: send FULL white on only 1 channel at a time, using the direct
    # cathode script. But now let's test the hypothesis of P6_5 and other pins.

    print("Let's test which pins have not been mapped yet.")
    print("For each test, say which physical row and color lit up,")
    print("or 'off' if nothing lit up.")
    print()
    print("Commands: Enter = next, 'q' = quit\n")

    tests = [
        # Test row=2, Green (enables P6_2) - which physical row is it?
        (2, 1, "row2-G → P6_2 (ambiguous: row 4 or 5, red?)"),
        # Test row=4, Green (enables P6_4) - came back off before
        (4, 1, "row4-G → P6_4 (came back off before - confirm)"),
    ]

    for (row, ch, descr) in tests:
        all_off(handle)
        time.sleep(0.05)
        data = make_frame(row, ch)
        ok = send_raw(handle, data)
        print(f"[{'OK' if ok else 'FAILED'}] {descr}")
        print("       Which row and color lit up?")
        resp = input("       > ").strip().lower()
        if resp == 'q':
            break

    print()
    print("=" * 60)
    print("Now let's check the whole row 1 (F-keys).")
    print("This confirms which framebuffer slot = F-keys.")
    print()
    print("Lighting 'row2, Blue' should light: Row 1 F-keys, RED (P6_0)")
    print("But we need to find: F-keys GREEN and BLUE")
    print()
    print("HYPOTHESIS: F-keys uses 3 scattered framebuffer slots.")
    print("Based on the pattern, it may be row4-G (P6_5?) and row5-something")
    print()

    # Test whether P6_5 exists as a cathode (enable through any free slot)
    # Slot (row=4, G) enables P6_4 = off. 
    # If P6_5 is F-keys Green, we need to find which slot enables it.
    # P6_5 is not in the current led_enable_sink, so we cannot test it with the current firmware!
    
    print("NOTE: P6_5 is not in the led_enable_sink of the current firmware.")
    print("To test P6_5, we need to rebuild with P6_5 in some slot.")
    print()
    print("Next step: rebuild the firmware with P6_5 in row5-R and test.")

    all_off(handle)
    kernel32.CloseHandle(handle)
    print("\nDiagnostics finished.")

if __name__ == "__main__":
    main()
