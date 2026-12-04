"""Shared helpers of the K552 tests: boots the emulated keyboard, presses keys and reads the reports."""
import os,re,sys
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from emu import Emu
root=os.path.dirname(os.path.dirname(HERE))
d=os.path.abspath(sys.argv[1]) if len(sys.argv)>1 else os.path.join(root,'build_redragon-k552')
h=open(root+'/src/platform/sh68f90a/sh68f90a.h',errors='replace').read()
FL0,FL1=0xe200,0xee00 # flash records
sf=lambda n:int(re.search(r'SFR\('+n+r',\s*(0x[0-9a-f]+)\)',h).group(1),16)
OEP2IF=1<<int(re.search(r'define _OEP2IF\s+\(1u << (\d)\)',h).group(1))
class E2(Emu):
    def __init__(s,d,flash=None):
        super().__init__(d); s.outq=[]; s.fl=[]; s.bad=0; s.halt=False
        end=max(i for i in range(65536) if s.rom[i])+1
        s.rom[end:]=b'\xff'*(65536-end)
        if flash: s.rom[FL0:FL1]=flash
    def wr(s,a,v):
        super().wr(a,v)
        if a==0xf6 and v==6:
            ad=s.sfr[0xf7]<<8|s.sfr[0xfb]
            if ad<FL0 or ad>=FL1: s.bad+=1; print('BAD FLASH ADDR',hex(ad))
            if s.sfr[0xf2]==0xe6:
                b=ad&0xfe00; s.rom[b:b+512]=b'\xff'*512; s.fl.append(('erase',hex(b)))
            elif s.sfr[0xf2]==0x6e:
                if s.rom[ad]!=0xff: s.bad+=1
                s.rom[ad]=s.sfr[0xfc]
        if a==0x91 and v==0 and s.n>1000: s.halt=True
    def step(s):
        if s.outq and not s.isr and s.sfr[0xa8]&0x80 and s.sfr[0xa9]&1 and not s.usbq:
            p=s.outq.pop(0); s.sfr[0x92]=0; s.sfr[0x93]=OEP2IF; s.sfr[0xa4]=len(p); s.x[0x1140:0x1140+len(p)]=p
            s.intr('usb',s.a_usb,3)
        super().step()
def boot(flash=None,p55=1,keys=(),hold=0):
    e=E2(d,flash); e.rdy={sf('EP1CON'):4,sf('EP2CON'):4}; e.cnt={sf('EP1CON'):sf('IEP1CNT'),sf('EP2CON'):sf('IEP2CNT')}; e.pwmcon=0xff80; e.es0=64
    e.keys=set(keys); mt=e.adr('_matrix_task'); e.watch={mt:0}
    while e.watch[mt]<3: e.step()
    run(e,hold); e.keys=set()
    e.usbq=[bytes([0,5,9,0,0,0,0,0]),bytes([0,9,1,0,0,0,0,0])]
    run(e,25); e.rep.clear(); return e
def run(e,ms):
    t=e.cyc+24000*ms
    while e.cyc<t and not e.halt: e.step()
def usb_reset(e): # the PC finds the keyboard again
    while e.isr or not e.sfr[0xa8]&0x80: e.step()
    e.sfr[0x93]=0; e.sfr[0x92]=1; e.intr('usb',e.a_usb,3); run(e,5)
    e.usbq=[bytes([0,5,9,0,0,0,0,0]),bytes([0,9,1,0,0,0,0,0])]
def usb_event(e,flag): # USBIF1 interrupt: 2 = suspend (PC asleep), 4 = resume
    while e.isr or not e.sfr[0xa8]&0x80: e.step()
    e.sfr[0x93]=0; e.sfr[0x92]=flag; e.intr('usb',e.a_usb,3); run(e,5)
def static(module,name): # address of a static variable
    return int(re.search(r'^ +([0-9A-F]{6}) +\d+ _'+name+':',open(os.path.join(d,'obj',module+'.rst'),errors='replace').read(),re.M).group(1),16)
def saved(e): return bytes(e.rom[FL0:FL1])
def reps(e):
    r=[(ep,x.hex()) for c,ep,x in e.rep if x[:1]!=b'\x07']; e.rep.clear(); return r
FN=(5,9)
def fn(e,key,hold=30):
    e.keys={FN}; run(e,30); reps(e); e.keys={FN,key}; run(e,hold); a=reps(e); e.keys={FN}; run(e,30); b=reps(e); e.keys=set(); run(e,30); return a,b,reps(e)
seq=0
def cmd(e,c,*args):
    global seq; seq=(seq+1)&255
    p=bytes([9,c,seq])+b''.join(bytes([a]) if isinstance(a,int) else bytes(a) for a in args); p=p.ljust(32,b'\0')
    e.rep.clear(); e.outq.append(p)
    for _ in range(150):
        run(e,2)
        for cc,ep,x in e.rep:
            if x[:1]==b'\x09' and x[1]==c and x[2]==seq and len(x)==32: e.rep.clear(); return x[3],x[4:]
    return None,b''
def rdreg(e,reg,n):
    o=b''
    while len(o)<n:
        k=min(28,n-len(o)); st,dt=cmd(e,2,reg,len(o)&255,len(o)>>8,k); assert st==0,st; o+=dt[:k]
    return o
def wrreg(e,reg,off,data):
    for i in range(0,len(data),25):
        c=data[i:i+25]; o=off+i; st,_=cmd(e,3,reg,o&255,o>>8,len(c),c); assert st==0,st
fails=0
def ck(name,ok,info=''):
    global fails; fails+=not ok; print(('ok  ' if ok else 'FAIL'),name,info,flush=True)
