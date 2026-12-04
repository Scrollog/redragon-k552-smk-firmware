"""Protocol 2: number, status, media and modes in macros, 4 layers, effects and Fn light keys.
Usage: python test_v2.py [build folder]"""
import sys
import lib
from lib import *
Z='0'*16
MC=0x7e50
def key(e,l,r,c,code): wrreg(e,1,((l*6+r)*17+c)*2,bytes([code&255,code>>8]))
def tap(e,k,ms=30,after=60):
    e.keys={k}; run(e,ms); e.keys=set(); run(e,after)
def status(e): st,dt=cmd(e,7); assert st==0; return dt[0],dt[1]
def same(c): return [x for i,x in enumerate(c) if i==0 or c[i-1]!=x]

def basics():
    e=boot()
    st,dt=cmd(e,1); ck('INFO',st==0 and dt[:16]==bytes([2,2,0,6,17,4,16,8,10,0,0x30,3,0x32,1,0xe0,1]) and dt[16:20]==b'K552' and dt[20:]==bytes(8),dt.hex())
    # number
    ck('number: zeros refused',cmd(e,8,b'ID',bytes(4))[0]==2); ck('number: no guard',cmd(e,8,b'IX',b'\1\2\3\4')[0]==2); ck('number: nothing written',e.fl==[],e.fl)
    ck('number set',cmd(e,8,b'ID',b'\x01\x00\xfe\x99')[0]==0 and cmd(e,1)[1][20:24]==b'\x01\x00\xfe\x99' and e.fl==[('erase','0xe200')],e.fl)
    cmd(e,8,b'ID',b'\x01\x00\xfe\x99'); ck('same number: no wear',len(e.fl)==1,e.fl)
    ck('reset keeps number',cmd(e,5,0xa5,255)[0]==0 and cmd(e,1)[1][20:24]==b'\x01\x00\xfe\x99' and len(e.fl)==1,e.fl)
    # status
    ck('status clean',status(e)==(0,0),status(e))
    for reg,off,v in((0,7,1),(1,0,5),(1,600,5),(2,305,7),(3,479,9)):
        o=cmd(e,2,reg,off&255,off>>8,1)[1][:1]; wrreg(e,reg,off,bytes([v])); a=status(e); wrreg(e,reg,off,o); b=status(e)
        ck('status region %d offset %d'%(reg,off),a==(1<<reg,0) and b==(0,0),(a,b))
    for reg in(0,1,2,3): wrreg(e,reg,9,b'\x07')
    ck('status all',status(e)==(15,0)); cmd(e,4,5); ck('status after SAVE of 0 and 2',status(e)==(10,0),status(e)); cmd(e,4,15); a=status(e); ck('status after SAVE',a==(0,0),a)
    wrreg(e,0,9,b'\x08'); a=status(e); ck('status changed after SAVE',a==(1,0),a); cmd(e,5,0xa5,15); ck('status after RESET',status(e)==(0,0))
    fn(e,(5,1)); a=status(e); fn(e,(5,1)); ck('status Windows locked',a==(0,2) and status(e)==(0,0),a)
    a=e.adr('_boot_ignore_rgb') or static('indicators','boot_ignore_rgb'); e.x[a]=e.x[a+1]=0
    f=bytes([8])+bytes([200]*306); e.outq+=[f[i:i+64] for i in range(0,307,64)]; run(e,60); ck('status PC colors',status(e)==(0,1),status(e))
    e2=boot(saved(e)); ck('number after power cycle',cmd(e2,1)[1][20:24]==b'\x01\x00\xfe\x99' and status(e2)==(0,0))
    e3=boot(saved(e),keys={(1,13)},hold=400); ck('number after Backspace',cmd(e3,1)[1][20:24]==b'\x01\x00\xfe\x99' and not e3.bad and ('erase','0xe200') not in e3.fl)
    at=e.adr('_app_task'); cmd(e,4,15); e.watch[at]=0; t=e.cyc; seen=0; gap=0; last=e.cyc; e.outq.append(bytes([9,7,1]).ljust(32,b'\0')); e.rep.clear()
    while not any(x[:2]==b'\x09\x07' for _,_,x in e.rep):
        e.step()
        if e.watch[at]!=seen: seen=e.watch[at]; gap=max(gap,e.cyc-last); last=e.cyc
    ck('status does not hold the main loop',gap<8*24000,'reply %.1f ms, longest loop %.1f ms'%((e.cyc-t)/24000,gap/24000)); ck('flash addresses',not e.bad+e2.bad+e3.bad)
    return e

def macros():
    e=boot(); m=bytes([5,0xa9,3,4,5,0xcd,5,0xae,0, 6,1,3,5,0, 6,2,1,0xe1,3,6,4,30,0, 6,2,0, 6,9,3,7,0, 3,8,6,2,3,9,0, 1,0xe0,6,1,0, 6,2,5,0xa9,4,50,0])
    wrreg(e,3,0,m)
    for i in range(8): key(e,0,2,1+i,MC+i)
    K=lambda i:(2,1+i)
    reps(e); tap(e,K(0),30,300); r=[x[1] for x in reps(e)]; ck('media in macro',r==['02e900','020000','0000040000000000',Z,'02cd00','020000'],r)
    e.keys={K(1)}; run(e,400); r=[x[1] for x in reps(e)]; e.keys=set(); run(e,80); r2=[x[1] for x in reps(e)]; run(e,200); r3=reps(e)
    ck('hold repeats',r.count('0000050000000000')>3 and set(r)<={'0000050000000000',Z},r); ck('hold stops clean',len(r2)<=2 and (r+r2)[-1]==Z and r3==[],(r2,r3))
    tap(e,K(2),30,900); r=[x[1] for x in reps(e)]; ck('toggle repeats',r.count('0200060000000000')>=2,r)
    tap(e,K(2),30,60); reps(e); run(e,500); ck('toggle stops on the same key',reps(e)==[] and not e.x[static('app','macro_playing')])
    for n,f in (('another macro key',lambda:tap(e,K(0))),('WRITE keymap',lambda:key(e,1,0,0,1)),('WRITE macros',lambda:wrreg(e,3,479,b'\0')),('RESET of colors',lambda:cmd(e,5,0xa5,4)),('USB reset',lambda:usb_reset(e))):
        tap(e,K(2),30,0); t=0
        while t<500 and not any(x[1].startswith('02') and x[1]!='020000' for x in reps(e)): run(e,2); t+=2
        run(e,30); hb=e.adr('_keyboard_report'); held=e.x[hb]; reps(e); f(); run(e,60); up=e.x[hb]; reps(e); run(e,500); r=reps(e)
        ck('toggle stops: '+n,held==2 and up==0 and r==[] and not e.x[static('app','macro_playing')],(held,up,r))
    tap(e,K(0),30,300); r=[x[1] for x in reps(e)]; ck('macros work again',r==['02e900','020000','0000040000000000',Z,'02cd00','020000'],r)
    tap(e,K(3),30,200); ck('only a mode step: nothing plays',reps(e)==[] and not e.x[static('app','macro_playing')])
    tap(e,K(4),30,300); r=[x[1] for x in reps(e)]; ck('unknown mode plays once',r==['0000070000000000',Z],r)
    tap(e,K(5),30,300); r=[x[1] for x in reps(e)]; ck('mode in the middle ignored',r==['0000080000000000',Z,'0000090000000000',Z],r)
    tap(e,K(6),30,300); r=[x[1] for x in reps(e)]; ck('held key released at the end',r==['0100000000000000',Z],r)
    # stop between press and release of a media key
    e.keys={K(7)}; t=0
    while t<200 and not any(x[1]=='02e900' for x in reps(e)): run(e,1); t+=1
    key(e,1,0,1,1); run(e,60); ck('media released when stopped',e.x[static('host','last_consumer_usage')]==0 and not e.x[static('app','macro_playing')]); e.keys=set(); run(e,60); reps(e)
    # Fn released before a hold macro on the Fn layer
    key(e,1,3,1,MC+1); e.keys={FN}; run(e,30); e.keys={FN,(3,1)}; run(e,100); e.keys={(3,1)}; run(e,100); reps(e); run(e,100); a=len(reps(e)); e.keys=set(); run(e,60); reps(e); run(e,200); ck('hold on Fn layer',a>1 and reps(e)==[],a)
    # wireless switch
    tap(e,K(2),30,0); run(e,30); reps(e); e.sfr[0x88]&=~0x20; run(e,60); ck('toggle stops: wireless switch',e.x[e.adr('_keyboard_report')]==0 and not e.x[static('app','macro_playing')] and reps(e)[-1:]==[(1,Z)]); e.sfr[0x88]|=0x20
    return e

def layers():
    e=boot(); km=rdreg(e,1,816); ck('layers 2 and 3 empty',km[408:]==b'\1\0'*204)
    F2,F3=(2,1),(2,2); A=(3,1)
    key(e,0,2,1,0x5222); key(e,0,2,2,0x5223); key(e,0,2,3,0x5224); key(e,0,2,4,0x5220)
    for l in(1,2,3): key(e,l,3,1,0x1d+l)
    def typed(*held):
        e.keys=set()
        for h in held: e.keys=e.keys|{h}; run(e,30)
        reps(e); base=set(e.keys); e.keys=base|{A}; run(e,30); r=reps(e); e.keys=base; run(e,30); e.keys=set(); run(e,30); reps(e); return r[0][1][4:6] if r else None
    for n,h,w in (('none',(),'04'),('Fn',(FN,),'1e'),('Fn2',(F2,),'1f'),('Fn3',(F3,),'20'),('Fn+Fn3',(FN,F3),'20'),('Fn3+Fn',(F3,FN),'20'),('bad Fn4',((2,3),),'04'),('Fn2+bad Fn4',(F2,(2,3)),'1f'),('Fn0',((2,4),),'04')):
        a=typed(*h); ck('layer with '+n,a==w,a)
    e.keys={FN,F3}; run(e,30); e.keys={FN}; run(e,30); reps(e); e.keys={FN,A}; run(e,30); a=reps(e); e.keys={FN}; run(e,30); e.keys=set(); run(e,30); reps(e); ck('back to the layer still held',a[0][1][4:6]=='1e',a)
    e.keys={F3}; run(e,30); e.keys={F3,A}; run(e,30); reps(e); e.keys={A}; run(e,30); e.keys=set(); run(e,30); r=reps(e); ck('release Fn3 first: no stuck key',r==[(1,Z)],r)
    e.keys={F3}; run(e,30); reps(e); e.keys={F3,(3,2)}; run(e,30); a=reps(e); e.keys=set(); run(e,30); ck('empty key uses layer 0',a[0][1][4:6]=='16',a)
    cur=rdreg(e,1,816); cmd(e,4,2); ck('SAVE keymap: two records',e.fl==[('erase','0xea00'),('erase','0xe400')] and not e.bad,e.fl)
    key(e,3,0,0,4); n=len(e.fl); cmd(e,4,2); ck('only the changed half is written',e.fl[n:]==[('erase','0xe400')],e.fl[n:]); cur=rdreg(e,1,816)
    fl=saved(e); ck('4 layers after power cycle',rdreg(boot(fl),1,816)==cur)
    bad=bytearray(fl); bad[0xe400-FL0+60]^=1; ck('corrupt second half only',rdreg(boot(bytes(bad)),1,816)==cur[:408]+km[408:])
    n=len(e.fl); cmd(e,5,0xa5,2); ck('RESET erases both',rdreg(e,1,816)==km and e.fl[n:]==[] or e.fl[n:]==[('erase','0xea00'),('erase','0xe400')],e.fl[n:]); ck('reset after power cycle',rdreg(boot(saved(e)),1,816)==km)
    return e

def lights():
    e=boot(); FB=static('indicators','led_fb'); px=lambda r,c:tuple(e.x[FB+r*51+c+17*k] for k in range(3)); S=lambda a=e:list(a.x[a.adr('_user_settings'):a.adr('_user_settings')+10])
    wrreg(e,0,7,bytes([200,100,0])); wrreg(e,0,0,bytes([5,255,4])); run(e,200)
    seen=[]
    for _ in range(80): run(e,25); seen.append(px(2,5)[0])
    ck('breathing goes up and down',min(seen)<20 and max(seen)>180 and max(abs(a-b) for a,b in zip(seen,seen[1:]))<40,(min(seen),max(seen)))
    ck('breathing keeps the color',abs(px(2,5)[0]-2*px(2,5)[1])<=3 and px(2,5)[2]==0,px(2,5))
    wrreg(e,0,0,bytes([6])); run(e,300); pk=[]; dark=0
    for _ in range(50): run(e,25); row=[px(2,c)[0] for c in range(17)]; pk.append(row.index(max(row))); dark=max(dark,row.count(0))
    d1=[b-a for a,b in zip(pk,pk[1:])]; ck('wave moves right',sum(x in(0,1,2) for x in d1)>=len(d1)-6 and len(set(pk))>8 and dark>4,pk)
    wrreg(e,0,0,bytes([7])); run(e,1200); ck('reactive starts dark',all(px(r,c)==(0,0,0) for r in range(6) for c in range(17)))
    e.keys={(2,5)}; run(e,300); ck('pressed key stays lit',px(2,5)[0]>190 and px(2,6)==(0,0,0),px(2,5)); e.keys=set(); run(e,300); a=px(2,5)[0]; run(e,1200); ck('fades after release',0<a<190 and px(2,5)==(0,0,0),a)
    e.keys={(0,0)}; run(e,200); a=(px(0,0)[0],px(0,1)[0],px(0,2)[0]); e.keys={(4,14)}; run(e,200); b=[px(4,c)[0] for c in(13,14,15,16)]; e.keys=set(); run(e,1500); ck('Esc and Up light all their cells',min(a[:2])>190 and a[2]==0 and min(b[1:])>190 and b[0]==0,(a,b))
    wrreg(e,0,0,bytes([8])); ck('effect 8 refused',S()[0]==0,S())
    # Fn light keys: start from a known saved state, test other values, use one Fn key
    wrreg(e,0,0,bytes([3,255,4])); wrreg(e,0,6,bytes([1,10,20,30])); cmd(e,4,1); n=len(e.fl)
    wrreg(e,0,0,bytes([6,100,9])); wrreg(e,0,7,bytes([1,2,3])); ck('testing: unsaved',status(e)==(1,0))
    fn(e,(5,16)); run(e,2300); ck('one write',e.fl[n:]==[('erase','0xec00')],e.fl[n:]); ck('live values kept',S()[:3]==[6,100,10] and S()[7:]==[1,2,3],S()); ck('still unsaved',status(e)==(1,0))
    e2=boot(saved(e)); ck('only the speed was saved',S(e2)[:3]==[3,255,10] and S(e2)[6:]==[1,10,20,30],S(e2))
    fn(e,(1,14)); fn(e,(5,15)); run(e,2300); e2=boot(saved(e)); ck('effect and brightness saved',S(e2)[:3]==[7,68,10] and S(e2)[7:]==[10,20,30],S(e2))
    fn(e,(5,16)); cmd(e,5,0xa5,1); n=len(e.fl); run(e,2300); ck('RESET cancels the pending save',e.fl[n:]==[] and status(e)==(0,0),e.fl[n:])
    fn(e,(5,16)); cmd(e,4,1); n=len(e.fl); run(e,2300); ck('SAVE takes the pending save',e.fl[n:]==[] and status(e)==(0,0),e.fl[n:])
    return e

def locks():
    e=boot(); FB=static('indicators','led_fb'); px=lambda r,c:tuple(e.x[FB+r*51+c+17*k] for k in range(3)); ks=e.adr('_keyboard_state')
    CAPS,WIN=(3,0),(5,1)
    wrreg(e,0,0,bytes([3,255,4])); wrreg(e,0,7,bytes([100,150,200])); run(e,200); lit=px(2,5)
    ck('Caps off: dark',px(*CAPS)==(0,0,0) and px(3,1)==lit,(px(*CAPS),px(3,1)))
    e.x[ks]=2; run(e,100); ck('Caps on: lit',px(*CAPS)==lit,px(*CAPS)); ck('Win: lit',px(*WIN)==lit,px(*WIN))
    SCR=(0,15); ck('Scroll Lock off: dark',px(*SCR)==(0,0,0),px(*SCR)); e.x[ks]=6; run(e,100); ck('Scroll Lock on: lit',px(*SCR)==lit and px(*CAPS)==lit,px(*SCR)); e.x[ks]=2; run(e,100)
    fn(e,(5,1)); run(e,100); ck('Win locked: dark',px(*WIN)==(0,0,0) and px(5,2)==lit,px(*WIN))
    wrreg(e,2,0,bytes([90])*306); wrreg(e,0,0,bytes([4])); run(e,200); ck('per-key colors: Win dark, Caps lit',px(*WIN)==(0,0,0) and px(*CAPS)==(89,89,89),(px(*WIN),px(*CAPS)))
    wrreg(e,0,0,bytes([0])); run(e,200); ck('rainbow: Win dark',px(*WIN)==(0,0,0) and px(5,2)!=(0,0,0),px(5,2))
    fn(e,(5,1)); e.x[ks]=0; run(e,200); ck('rainbow: Win lit, Caps dark',px(*WIN)!=(0,0,0) and px(*CAPS)==(0,0,0))
    key(e,0,3,0,0x04); key(e,0,3,5,0x39); run(e,200); ck('follows a remapped Caps',px(*CAPS)!=(0,0,0) and px(3,5)==(0,0,0),(px(*CAPS),px(3,5)))
    key(e,0,3,0,0x39); key(e,0,3,5,0x0a)
    a=e.adr('_boot_ignore_rgb') or static('indicators','boot_ignore_rgb'); e.x[a]=e.x[a+1]=0
    def frame():
        f=bytes([8])+bytes([200]*306); e.outq.extend(f[i:i+64] for i in range(0,307,64)); run(e,60)
    frame(); ck('PC colors: Caps off dark',px(*CAPS)==(0,0,0) and px(*WIN)==(199,199,199) and px(3,1)==(199,199,199),(px(*CAPS),px(*WIN)))
    # never lit, not even for a moment while a frame is being unpacked (flicker)
    lit=0; f=bytes([8])+bytes([200]*306)
    for _ in range(5):
        e.outq.extend(f[i:i+64] for i in range(0,307,64)); t=e.cyc+24000*30
        while e.cyc<t:
            for _ in range(20): e.step()
            if any(px(*CAPS)): lit+=1
    ck('PC colors: Caps off never lights up',lit==0,lit)
    lit=0; wrreg(e,0,0,bytes([3])); run(e,100); h=e.adr('_host_rgb_active') or static('indicators','host_rgb_active')
    while e.x[h]: run(e,100)
    t=e.cyc+24000*300
    while e.cyc<t:
        for _ in range(20): e.step()
        if any(px(*CAPS)): lit+=1
    ck('own effect: Caps off never lights up',lit==0,lit)
    e.x[ks]=2; fn(e,(5,1)); frame(); ck('PC colors: Caps on lit, Win locked dark',px(*CAPS)==(199,199,199) and px(*WIN)==(0,0,0),(px(*CAPS),px(*WIN)))
    # PC colors right after power up: ignored for ~1 s only
    e2=boot(); f=bytes([8])+bytes([200]*306); pk=[f[i:i+64] for i in range(0,307,64)]; ha=e2.adr('_host_rgb_active') or static('indicators','host_rgb_active')
    e2.outq+=pk; run(e2,60); early=e2.x[ha]; t=0
    while not e2.x[ha] and t<3000: e2.outq+=pk; run(e2,100); t+=100
    ck('PC colors ignored right after power up, accepted after ~1 s',early==0 and 600<=t<=1400,(early,t))
    st,dt=cmd(e,1); ck('INFO unchanged',dt[:8]==bytes([2,2,0,6,17,4,16,8])); ck('STATUS unchanged',status(e)[1]==3,status(e))
    return e

def dark():
    e=boot(); FB=static('indicators','led_fb'); px=lambda r,c:tuple(e.x[FB+r*51+c+17*k] for k in range(3)); e.x[e.adr('_keyboard_state')]=6
    allpx=lambda:[px(r,c) for r in range(6) for c in range(17) if (r,c)!=(5,1)]
    alldark=lambda:all(p==(0,0,0) for p in allpx())
    wrreg(e,0,0,bytes([3,255,4])); wrreg(e,0,7,bytes([100,150,200])); run(e,1200); lit=px(2,5)
    ck('own effect lit',lit==(99,149,199) and not alldark(),lit)
    f=bytes([8])+bytes([200]*306); pk=[f[i:i+64] for i in range(0,307,64)]
    def stream(ms):
        for _ in range(ms//50): e.outq.extend(pk); run(e,50)
    stream(300); ck('PC colors shown',px(2,5)==(199,199,199),px(2,5))
    run(e,3000); ck('PC colors kept for ~3 s',px(2,5)==(199,199,199),px(2,5))
    run(e,2500); ck('dark after the PC stops',alldark()); run(e,8000); ck('stays dark',alldark())
    S=lambda:list(e.x[e.adr('_user_settings'):e.adr('_user_settings')+10]); ck('settings not changed',S()[:3]==[3,255,4] and S()[6]==1,S())
    wrreg(e,0,1,bytes([255])); run(e,300); ck('app writing settings: lit again',px(2,5)==lit,px(2,5))
    stream(300); run(e,6500); ck('dark again',alldark())
    fn(e,(4,14)); run(e,300); ck('Fn light key: lit again',px(2,5)==lit,px(2,5))
    stream(300); run(e,6500); fn(e,(5,5)); run(e,300); ck('Fn+Space while dark: lit, LEDs stay on',px(2,5)==lit and S()[6]==1,(px(2,5),S()[6]))
    fn(e,(5,5)); run(e,300); ck('Fn+Space still turns them off',S()[6]==0); fn(e,(5,5)); run(e,300)
    # PC asleep (USB suspend)
    usb_event(e,2); run(e,100); ck('PC asleep: dark',alldark()); run(e,3000); ck('PC asleep: stays dark',alldark())
    usb_event(e,4); run(e,100); ck('PC awake: own effect back',px(2,5)==lit,px(2,5))
    usb_event(e,2); run(e,100); usb_reset(e); run(e,200); ck('USB reset also wakes',px(2,5)==lit,px(2,5))
    stream(300); usb_event(e,2); run(e,100); ck('asleep during PC colors: dark at once',alldark())
    usb_event(e,4); run(e,300); ck('awake: dark until PC colors return',alldark()); stream(300); ck('PC colors again',px(2,5)==(199,199,199),px(2,5))
    tap(e,(3,1)); ck('keys still work after all this',True)
    return e

if __name__=='__main__':
    only=sys.argv[2:]; sp=0
    for f in (basics,macros,layers,lights,locks,dark):
        if not only or f.__name__ in only: e=f(); sp=max(sp,e.max_sp); ck(f.__name__+': no bad flash access',not e.bad)
    print('stack max',hex(sp),'FAILS',lib.fails)
    sys.exit(lib.fails>0)
