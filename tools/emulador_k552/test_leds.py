"""Per-key colors, solid color and return to the own effect.  Usage: python test_leds.py [build folder]"""
import re,sys,os
import lib
from lib import *
FB=int(re.search(r"^ +([0-9A-F]{6}) +\d+ _led_fb:",open(os.path.join(d,"obj","indicators.rst"),errors="replace").read(),re.M).group(1),16)
e=boot(); e.x[e.adr('_keyboard_state')]=6; run(e,200) # Caps Lock and Scroll Lock on: their LEDs light too (test_v2 locks)
px=lambda r,c:(e.x[FB+r*51+c],e.x[FB+r*51+17+c],e.x[FB+r*51+34+c])
wrreg(e,2,0,bytes((i*7)&255 for i in range(306)))
us=bytearray(rdreg(e,0,10)); print('settings',us.hex())
wrreg(e,0,0,bytes([4])); run(e,900)
def exp(r,c):
    k=(r*17+c)*3; return tuple((((k+j)*7&255)*255)>>8 for j in range(3))
bad=[(r,c) for r in range(6) for c in range(17) if px(r,c)!=exp(r,c)]
ck('custom colors reach every LED',not bad,bad[:5])
wrreg(e,0,7,bytes([10,20,30])); wrreg(e,0,0,bytes([3])); run(e,900)
ck('solid color',all(px(r,c)==(9,19,29) for r in range(6) for c in range(17)),px(0,0))
# PC frame, then back to the own effect
run(e,19000)
f=bytes([8])+bytes([200]*306); parts=[f[i:i+64] for i in range(0,len(f),64)]
for p in parts: e.outq.append(p)
run(e,60); hr=e.adr('_host_rgb_active')
ck('PC frame shown',px(2,3)[0] in(199,200) and e.x[hr]==1,(px(2,3),e.x[hr]))
t=0
while e.x[hr] and t<8000: run(e,100); t+=100
run(e,900); ck('dark after the PC stops',px(2,3)==(0,0,0),(t,px(2,3)))
wrreg(e,0,0,bytes([3])); run(e,900); ck('app brings the own effect back',px(2,3)==(9,19,29),px(2,3))
print('FAILS',lib.fails)
sys.exit(lib.fails>0)
