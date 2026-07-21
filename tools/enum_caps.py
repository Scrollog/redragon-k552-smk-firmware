import ctypes, ctypes.wintypes as wt
setup=ctypes.windll.setupapi; hid=ctypes.windll.hid; k32=ctypes.windll.kernel32
class GUID(ctypes.Structure): _fields_=[("D1",ctypes.c_ulong),("D2",ctypes.c_ushort),("D3",ctypes.c_ushort),("D4",ctypes.c_ubyte*8)]
class DID(ctypes.Structure): _fields_=[("cb",ctypes.c_ulong),("g",GUID),("f",ctypes.c_ulong),("r",ctypes.c_void_p)]
class DET(ctypes.Structure): _fields_=[("cb",ctypes.c_ulong),("p",ctypes.c_wchar*260)]
class ATTR(ctypes.Structure): _fields_=[("Size",ctypes.c_ulong),("VID",ctypes.c_ushort),("PID",ctypes.c_ushort),("Ver",ctypes.c_ushort)]
class CAPS(ctypes.Structure): _fields_=[("Usage",ctypes.c_ushort),("UsagePage",ctypes.c_ushort),("InputLen",ctypes.c_ushort),("OutputLen",ctypes.c_ushort),("FeatureLen",ctypes.c_ushort),("rsv",ctypes.c_ushort*17),("f1",ctypes.c_ushort),("f2",ctypes.c_ushort),("f3",ctypes.c_ushort),("f4",ctypes.c_ushort),("f5",ctypes.c_ushort),("f6",ctypes.c_ushort),("f7",ctypes.c_ushort),("f8",ctypes.c_ushort),("f9",ctypes.c_ushort),("f10",ctypes.c_ushort)]
g=GUID(); hid.HidD_GetHidGuid(ctypes.byref(g))
h=setup.SetupDiGetClassDevsW(ctypes.byref(g),None,None,0x12)
di=DID(); di.cb=ctypes.sizeof(DID); i=0
setup.SetupDiGetClassDevsW.restype=ctypes.c_void_p
while setup.SetupDiEnumDeviceInterfaces(ctypes.c_void_p(h),None,ctypes.byref(g),i,ctypes.byref(di)):
    i+=1; d=DET(); d.cb=8
    if setup.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(h),ctypes.byref(di),ctypes.byref(d),ctypes.sizeof(d),None,None):
        path=d.p
        hh=k32.CreateFileW(path,0,3,None,3,0,None)
        if hh and hh!=-1 and hh!=0xFFFFFFFFFFFFFFFF:
            a=ATTR(); a.Size=ctypes.sizeof(ATTR)
            if hid.HidD_GetAttributes(ctypes.c_void_p(hh),ctypes.byref(a)) and a.VID==0x1209 and a.PID==0x5552:
                pp=ctypes.c_void_p()
                if hid.HidD_GetPreparsedData(ctypes.c_void_p(hh),ctypes.byref(pp)):
                    c=CAPS()
                    if hid.HidP_GetCaps(pp,ctypes.byref(c))==0x110000:
                        print(f"usage_page=0x{c.UsagePage:04X} usage=0x{c.Usage:04X} feat_len={c.FeatureLen} in={c.InputLen} | {path.split('#')[2][:22] if len(path.split('#'))>2 else path}")
                    hid.HidD_FreePreparsedData(pp)
            k32.CloseHandle(ctypes.c_void_p(hh))
print("fim")
