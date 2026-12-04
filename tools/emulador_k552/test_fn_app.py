"""Teclas Fn, protocolo do app, macros e gravacao.  Uso: python test_fn_app.py [pasta do build]"""
import sys
import lib
from lib import *
if __name__=='__main__':
    e=boot(); xs=e.adr('_user_settings'); S=lambda: list(e.x[xs:xs+10])
    ck('boot settings',S()[:3]==[0,255,4] and S()[6]==1,S())
    exp={'F1 explorer':((0,2),0x194),'F2 browser':((0,3),0x223),'F3 calc':((0,4),0x192),'F4 player':((0,5),0x183),'F5 prev':((0,6),0xb6),'F6 next':((0,7),0xb5),'F7 play/pause':((0,8),0xcd),'F8 stop':((0,9),0xb7),'F9 mute':((0,10),0xe2),'F10 vol-':((0,11),0xea),'F11 vol+':((0,12),0xe9),'F12 mail':((0,13),0x18a)}
    for n,(k,u) in exp.items():
        a,b,c=fn(e,k); want='02%02x%02x'%(u&255,u>>8)
        ck(n,a==[(2,want)] and b==[(2,'020000')] and c==[],(a,b,c))
    # vol+ held, Fn released first: no stuck key
    e.keys={FN}; run(e,30); e.keys={FN,(0,12)}; run(e,30); reps(e); e.keys={(0,12)}; run(e,30); e.keys=set(); run(e,30); r=reps(e)
    ck('release Fn before vol+',r==[(2,'020000')],r)
    # base key held while tapping Fn
    e.keys={(3,1)}; run(e,30); e.keys={(3,1),FN}; run(e,30); e.keys={(3,1)}; run(e,30); r=reps(e); e.keys=set(); run(e,30); r2=reps(e)
    ck('A held through Fn',r==[(1,'0000040000000000')] and r2==[(1,'0000000000000000')],(r,r2))
    v=S(); fn(e,(5,5)); ck('Fn+space off',S()[6]==0); fn(e,(5,5)); ck('Fn+space on',S()[6]==1)
    fn(e,(1,14)); ck('Fn+ins next effect',S()[0]==1,S()[0])
    for i in range(4): fn(e,(1,14))
    ck('effects wrap',S()[0]==0,S()[0])
    fn(e,(5,15)); ck('Fn+down',S()[1]==223,S()[1]); fn(e,(4,14)); ck('Fn+up',S()[1]==255,S()[1])
    fn(e,(5,16)); ck('Fn+right faster',S()[2]==5,S()[2]); fn(e,(5,14)); ck('Fn+left slower',S()[2]==4,S()[2])
    e.keys={(5,1)}; run(e,30); e.keys=set(); run(e,30); r=reps(e); ck('Win works',r==[(1,'0800000000000000'),(1,'0000000000000000')],r)
    fn(e,(5,1)); e.keys={(5,1)}; run(e,30); e.keys=set(); run(e,30); r=reps(e); ck('Win locked',r==[],r)
    fn(e,(5,1)); e.keys={(5,1)}; run(e,30); e.keys=set(); run(e,30); r=reps(e); ck('Win unlocked',len(r)==2,r)
    n0=len(e.fl); fn(e,(5,15)); ck('no flash write right away',len(e.fl)==n0,e.fl[n0:]); run(e,2300); ck('saved after ~2 s, one erase',[x for x in e.fl[n0:]]==[('erase','0xec00')],e.fl[n0:])
    # app protocol
    st,dt=cmd(e,1); ck('INFO',st==0 and dt[:8]==bytes([1,1,0,6,17,2,16,5]),dt[:16].hex())
    km=rdreg(e,1,408); ck('keymap A',km[(3*17+1)*2:(3*17+1)*2+2]==b'\x04\0')
    wrreg(e,1,(3*17+1)*2,b'\x05\0'); e.keys={(3,1)}; run(e,30); e.keys=set(); run(e,30); r=reps(e); ck('remap A->B',r[0][1]=='0000050000000000' and r[1][1]=='0'*16,r)
    ck('bad region',cmd(e,2,9,0,0,4)[0]==2); ck('bad offset',cmd(e,2,1,0x98,1,4)[0]==2); ck('edge offset',cmd(e,2,1,0x96,1,2)[0]==0); ck('too long read',cmd(e,2,1,0,0,29)[0]==2); ck('too long write',cmd(e,3,1,0,0,26)[0]==2); ck('off ffff',cmd(e,2,1,0xff,0xff,2)[0]==2); ck('unknown cmd',cmd(e,0x77)[0]==1); ck('reset no guard',cmd(e,5,0,15)[0]==2); ck('restart no guard',cmd(e,6)[0]==2)
    cols=bytes((i*7)&255 for i in range(306)); wrreg(e,2,0,cols); ck('colors',rdreg(e,2,306)==cols)
    wrreg(e,0,0,bytes([4,255,4])); run(e,60)
    wrreg(e,0,0,bytes([200,255,99])); ck('clamp',S()[0]==0 and S()[2]==16,S()[:3])
    # macro 0: shift down, A tap, shift up ; macro 1: B, delay 50ms, C
    m=bytes([1,0xe1,3,4,2,0xe1,0, 3,5,4,5,3,6,0]); wrreg(e,3,0,m)
    ck('macro readback',rdreg(e,3,28)[:len(m)]==m)
    mc=0x7e40+16; wrreg(e,1,(3*17+2)*2,bytes([mc&255,mc>>8])); wrreg(e,1,(3*17+3)*2,bytes([(mc+1)&255,mc>>8]))
    print('macro0 code',hex(mc))
    e.keys={(3,2)}; run(e,30); e.keys=set(); run(e,200); r=reps(e); ck('macro 0',[x[1] for x in r]==['0200000000000000','0200040000000000','0200000000000000','0000000000000000'],r)
    e.keys={(3,3)}; run(e,30); e.keys=set(); run(e,300); r=[x[1] for x in reps(e)]; ck('macro 1',r==['0000050000000000','0'*16,'0000060000000000','0'*16],r)
    e.keys={(3,2)}; run(e,30); e.keys={(3,2),(2,1)}; run(e,30); e.keys=set(); run(e,200); r=reps(e); ck('typing during macro ends clean',r[-1][1]=='0'*16,r)
    st,_=cmd(e,4,15); run(e,50); ck('SAVE all',st==0 and e.bad==0,(e.fl[-4:],e.bad))
    fl=bytes(e.rom[0xe600:0xee00]); e2=boot(fl); ck('persist keymap',rdreg(e2,1,408)[(3*17+1)*2:(3*17+1)*2+2]==b'\x05\0'); ck('persist colors',rdreg(e2,2,306)==cols); ck('persist macro',rdreg(e2,3,28)[:len(m)]==m)
    e2.keys={(0,4+0)}; run(e2,5); e2.keys=set(); run(e2,30); reps(e2)
    e2.keys={FN}; run(e2,30); e2.keys={FN,(0,0)}; run(e2,40); ck('Fn+Esc restarts',e2.halt)
    bad=bytearray(fl); bad[0x400+50]^=1; e3=boot(bytes(bad)); ck('corrupt keymap -> defaults',rdreg(e3,1,408)[(3*17+1)*2:(3*17+1)*2+2]==b'\x04\0')
    e4=boot(fl,keys={(1,13)},hold=400); ck('Backspace at boot resets',rdreg(e4,1,408)==km and e4.bad==0,e4.fl)
    # RGB stream + cut frame
    fr=bytes([8])+bytes(range(256))[:50]*6+bytes(6)
    pk=[fr[i:i+64] for i in range(0,307,64)]
    off=e.adr('_boot_ignore_rgb')
    e5=boot(); ha=e5.adr('_host_rgb_active'); hp=e5.adr('_rgb_rx_buf'); run(e5,100)
    e5.outq+=pk; run(e5,30); ck('frame received',bytes(e5.x[hp:hp+306])==fr[1:],'')
    e5.outq+=pk[:2]+[pk[4]]; run(e5,10); e5.outq+=pk; run(e5,30); ck('recovers after cut frame',bytes(e5.x[hp:hp+306])==fr[1:])
    ck('cmd after stream',cmd(e5,1)[0]==0)
    print('stack max',hex(max(e.max_sp,e2.max_sp,e5.max_sp)),'FAILS',lib.fails)
    sys.exit(lib.fails>0)
