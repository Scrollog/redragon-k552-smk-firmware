"""Small 8051 emulator with the K552 key matrix, UART, USB endpoints and PWM interrupt."""
import re, sys

P = {0x80: 0, 0x90: 1, 0x98: 2, 0xa0: 3, 0xb0: 4, 0x88: 5, 0xc0: 6, 0xf8: 7}
COLS = [(0x88, 0), (0x88, 1), (0x88, 2), (0xa0, 5), (0xa0, 4), (0xa0, 3), (0xa0, 2), (0xa0, 1), (0xa0, 0),
        (0x98, 5), (0x98, 4), (0x98, 3), (0x98, 2), (0x98, 1), (0x98, 0), (0x90, 5), (0x90, 4)]
ROWS = [(0xf8, 0), (0xf8, 1), (0xf8, 2), (0xf8, 3), (0x88, 3), (0x88, 4)]


class Emu:
    def __init__(s, d):
        mp = open(d + '/redragon-k552_default_smk.map', errors='replace').read()
        s.mp = mp
        s.rom = bytearray(65536)
        for l in open(d + '/redragon-k552_default_smk.ihx'):
            b = bytes.fromhex(l.strip()[1:])
            if b[3] == 0:
                a = b[1] << 8 | b[2]
                s.rom[a:a + b[0]] = b[4:4 + b[0]]
        s.ir = bytearray(256); s.sfr = bytearray(256); s.x = bytearray(65536)
        for p in P:
            s.sfr[p] = 0xff
        s.sfr[0x81] = 7
        s.pc = 0; s.cyc = 0; s.n = 0
        s.keys = set(); s.isr = []; s.next_pwm = None
        s.uart = bytearray(); s.rep = []; s.hits = {}
        s.a_delay = s.adr('_delay_us'); s.a_pwm = s.adr('_pwm_interrupt_handler')
        s.a_uart = s.adr('_uart_interrupt_handler'); s.a_usb = s.adr('_usb_interrupt_handler')
        s.usbq = []; s.ep2out = False; s.ti_at = None
        s.pwm_time = 0; s.pwm_n = 0; s.pwm_start = 0; s.max_sp = 0
        s.watch = {}
        s.eprdy = {}

    def adr(s, n):
        m = re.search(r'([0-9A-F]{8})\s+' + n + r'\s', s.mp)
        return int(m.group(1), 16) if m else None

    # -- memory
    def rd(s, a, latch=False):
        if a < 128:
            return s.ir[a]
        if a in P and not latch:
            v = s.sfr[a]
            if s.keys:
                for r, (pa, bit) in enumerate(ROWS):
                    if pa == a:
                        for c, (ca, cb) in enumerate(COLS):
                            if (r, c) in s.keys and not (s.sfr[ca] >> cb) & 1:
                                v &= ~(1 << bit)
            return v
        if a == 0xbc:
            return s.sfr[a] | 4
        if a == 0xd0:
            v = s.sfr[a] & 0xfe
            return v | (bin(s.sfr[0xe0]).count('1') & 1)
        return s.sfr[a]

    def wr(s, a, v):
        v &= 255
        if a < 128:
            s.ir[a] = v
            return
        s.sfr[a] = v
        if a == 0x81 and v > s.max_sp:
            s.max_sp = v
        if a == 0xaa:
            s.uart.append(v); s.ti_at = s.cyc + 4000
        if a in (0x99, 0x9a) and (a, v) and v & s.rdy.get(a, 0):
            base, cnt = (0x1120, 0x1f) if a == 0x99 else (0x1180, 0x7f)
            n = s.sfr[s.cnt[a]] & cnt
            s.rep.append((s.cyc, 1 if a == 0x99 else 2, bytes(s.x[base:base + n])))
            s.eprdy[a] = s.cyc + 24000 * (1 if a == 0x99 else 1)

    def rb(s, b, latch=False):
        if b < 128:
            return (s.ir[0x20 + (b >> 3)] >> (b & 7)) & 1
        return (s.rd(b & 0xf8, latch) >> (b & 7)) & 1

    def wb(s, b, v):
        if b < 128:
            a = 0x20 + (b >> 3)
            s.ir[a] = (s.ir[a] & ~(1 << (b & 7)) & 255) | (v << (b & 7))
        else:
            a = b & 0xf8
            s.wr(a, (s.rd(a, True) & ~(1 << (b & 7)) & 255) | (v << (b & 7)))

    def push(s, v):
        sp = (s.sfr[0x81] + 1) & 255
        s.sfr[0x81] = sp; s.ir[sp] = v & 255
        if sp > s.max_sp:
            s.max_sp = sp

    def pop(s):
        sp = s.sfr[0x81]; v = s.ir[sp]; s.sfr[0x81] = (sp - 1) & 255
        return v

    def call(s, a):
        s.push(s.pc & 255); s.push(s.pc >> 8); s.pc = a

    def intr(s, name, a, pri):
        s.call(a); s.isr.append((name, pri, s.sfr[0x81]))

    # -- run
    def step(s):
        c = s.cyc
        for a in (0x99, 0x9a):
            if a in s.eprdy and c >= s.eprdy[a]:
                s.sfr[a] &= ~s.rdy[a] & 255; del s.eprdy[a]
        if s.ti_at is not None and c >= s.ti_at:
            s.sfr[0xd8] |= 2; s.ti_at = None
        pri = s.isr[-1][1] if s.isr else 0
        if s.sfr[0xa8] & 0x80:
            if pri < 4 and s.sfr[0xa9] & 2 and s.x[0xff80] & 0x80 and s.next_pwm is not None and c >= s.next_pwm:
                s.pwm_start = c; s.next_pwm = None; s.pwm_n += 1
                s.intr('pwm', s.a_pwm, 4)
            elif pri < 3 and s.usbq and s.sfr[0xa9] & 1:
                s.sfr[0x92] = 0x10; s.x[0x1100:0x1108] = s.usbq.pop(0)
                s.intr('usb', s.a_usb, 3)
            elif pri < 2 and s.sfr[0xa9] & s.es0 and s.sfr[0xd8] & 2:
                s.intr('uart', s.a_uart, 2)
        if s.next_pwm is None and s.x[0xff80] & 0x80 and not any(i[0] == 'pwm' for i in s.isr):
            s.next_pwm = s.cyc + 1024
        if s.pc == s.a_delay:  # shortcut
            n = s.sfr[0x82] | s.sfr[0x83] << 8
            s.cyc += 24 * n + 8
            h = s.pop(); l = s.pop(); s.pc = h << 8 | l
            rb = s.sfr[0xd0] & 0x18
            s.ir[rb + 6] = 0; s.ir[rb + 7] = 0
            return
        if s.pc in s.watch:
            s.watch[s.pc] += 1
        s.exec()

    def exec(s):
        rom = s.rom; pc = s.pc; op = rom[pc]; b1 = rom[(pc + 1) & 65535]; b2 = rom[(pc + 2) & 65535]
        lo = op & 15; hi = op >> 4; sfr = s.sfr; bank = sfr[0xd0] & 0x18
        s.n += 1
        cy = 2

        def rel(o, ln):
            t = pc + ln
            return (t + (o - 256 if o > 127 else o)) & 65535
        A = sfr[0xe0]

        def src(i):
            if i == 4: return b1
            if i == 5: return s.rd(b1)
            if i in (6, 7): return s.ir[s.ir[bank + (i & 1)]]
            return s.ir[bank + i - 8]

        def add(v, c):
            t = A + v + c
            f = sfr[0xd0] & 0x3b
            if t > 255: f |= 0x80
            if (A & 15) + (v & 15) + c > 15: f |= 0x40
            if (~(A ^ v) & (A ^ t)) & 0x80: f |= 4
            sfr[0xd0] = f; sfr[0xe0] = t & 255

        def sub(v, c):
            t = A - v - c
            f = sfr[0xd0] & 0x3b
            if t < 0: f |= 0x80
            if (A & 15) - (v & 15) - c < 0: f |= 0x40
            if ((A ^ v) & (A ^ t)) & 0x80: f |= 4
            sfr[0xd0] = f; sfr[0xe0] = t & 255
        C = sfr[0xd0] >> 7
        ln = 1
        if op == 0: cy = 1
        elif (op & 0x1f) == 1:
            s.pc = ((pc + 2) & 0xf800) | ((op >> 5) << 8) | b1; s.cyc += 5; return
        elif (op & 0x1f) == 0x11:
            s.pc = pc + 2; s.call(((pc + 2) & 0xf800) | ((op >> 5) << 8) | b1); s.cyc += 7; return
        elif op == 0x02: s.pc = b1 << 8 | b2; s.cyc += 5; return
        elif op == 0x12: s.pc = pc + 3; s.call(b1 << 8 | b2); s.cyc += 7; return
        elif op == 0x22 or op == 0x32:
            h = s.pop(); l = s.pop(); s.pc = h << 8 | l; s.cyc += 8
            if op == 0x32 and s.isr:
                nm = s.isr.pop()
                if nm[0] == 'pwm': s.pwm_time += s.cyc - s.pwm_start
            return
        elif op == 0x10:
            if s.rb(b1, True): s.wb(b1, 0); s.pc = rel(b2, 3); s.cyc += 6; return
            ln = 3
        elif op == 0x20 or op == 0x30:
            s.pc = rel(b2, 3) if s.rb(b1) == (op == 0x20) else pc + 3; s.cyc += 6; return
        elif op in (0x40, 0x50): s.pc = rel(b1, 2) if C == (op == 0x40) else pc + 2; s.cyc += 4; return
        elif op in (0x60, 0x70): s.pc = rel(b1, 2) if (A == 0) == (op == 0x60) else pc + 2; s.cyc += 4; return
        elif op == 0x80: s.pc = rel(b1, 2); s.cyc += 4; return
        elif op == 0x73: s.pc = ((sfr[0x83] << 8 | sfr[0x82]) + A) & 65535; s.cyc += 6; return
        elif op == 0x03: sfr[0xe0] = (A >> 1 | A << 7) & 255
        elif op == 0x13: sfr[0xe0] = A >> 1 | C << 7; sfr[0xd0] = (sfr[0xd0] & 127) | (A & 1) << 7
        elif op == 0x23: sfr[0xe0] = (A << 1 | A >> 7) & 255
        elif op == 0x33: sfr[0xe0] = (A << 1 | C) & 255; sfr[0xd0] = (sfr[0xd0] & 127) | (A & 0x80)
        elif hi in (0, 1) and lo >= 4:
            d = 1 if hi == 0 else -1
            if lo == 4: sfr[0xe0] = (A + d) & 255
            elif lo == 5: s.wr(b1, s.rd(b1, True) + d); ln = 2
            elif lo < 8: i = s.ir[bank + (lo & 1)]; s.ir[i] = (s.ir[i] + d) & 255
            else: s.ir[bank + lo - 8] = (s.ir[bank + lo - 8] + d) & 255
        elif hi in (2, 3) and lo >= 4: add(src(lo), C if hi == 3 else 0); ln = 2 if lo < 6 else 1
        elif hi == 9 and lo >= 4: sub(src(lo), C); ln = 2 if lo < 6 else 1
        elif hi in (4, 5, 6) and lo >= 2:
            f = (lambda a, b: a | b) if hi == 4 else (lambda a, b: a & b) if hi == 5 else (lambda a, b: a ^ b)
            if lo == 2: s.wr(b1, f(s.rd(b1, True), A)); ln = 2
            elif lo == 3: s.wr(b1, f(s.rd(b1, True), b2)); ln = 3
            else: sfr[0xe0] = f(A, src(lo)); ln = 2 if lo < 6 else 1
        elif hi == 7 and lo >= 4:
            if lo == 4: sfr[0xe0] = b1; ln = 2
            elif lo == 5: s.wr(b1, b2); ln = 3
            elif lo < 8: s.ir[s.ir[bank + (lo & 1)]] = b1; ln = 2
            else: s.ir[bank + lo - 8] = b1; ln = 2
        elif op == 0x72: sfr[0xd0] = (sfr[0xd0] & 127) | (C | s.rb(b1)) << 7; ln = 2
        elif op == 0x82: sfr[0xd0] = (sfr[0xd0] & 127) | (C & s.rb(b1)) << 7; ln = 2
        elif op == 0xa0: sfr[0xd0] = (sfr[0xd0] & 127) | (C | 1 - s.rb(b1)) << 7; ln = 2
        elif op == 0xb0: sfr[0xd0] = (sfr[0xd0] & 127) | (C & 1 - s.rb(b1)) << 7; ln = 2
        elif op == 0xa2: sfr[0xd0] = (sfr[0xd0] & 127) | s.rb(b1) << 7; ln = 2
        elif op == 0x92: s.wb(b1, C); ln = 2
        elif op == 0xb2: s.wb(b1, 1 - s.rb(b1, True)); ln = 2
        elif op == 0xb3: sfr[0xd0] ^= 0x80
        elif op == 0xc2: s.wb(b1, 0); ln = 2
        elif op == 0xc3: sfr[0xd0] &= 127
        elif op == 0xd2: s.wb(b1, 1); ln = 2
        elif op == 0xd3: sfr[0xd0] |= 128
        elif op == 0x83: sfr[0xe0] = rom[(A + pc + 1) & 65535]; cy = 7
        elif op == 0x93: sfr[0xe0] = rom[(A + (sfr[0x83] << 8 | sfr[0x82])) & 65535]; cy = 7
        elif op == 0x84:
            B = sfr[0xf0]; sfr[0xd0] &= 0x7b
            if B: sfr[0xe0], sfr[0xf0] = A // B, A % B
            else: sfr[0xd0] |= 4
            cy = 11
        elif op == 0xa4:
            t = A * sfr[0xf0]; sfr[0xe0] = t & 255; sfr[0xf0] = t >> 8
            sfr[0xd0] = (sfr[0xd0] & 0x7b) | (4 if t > 255 else 0); cy = 11
        elif hi == 8 and lo >= 5:
            v = s.rd(b1) if lo == 5 else s.ir[s.ir[bank + (lo & 1)]] if lo < 8 else s.ir[bank + lo - 8]
            if lo == 5: s.wr(b2, v); ln = 3
            else: s.wr(b1, v); ln = 2
        elif op == 0x90: sfr[0x83] = b1; sfr[0x82] = b2; ln = 3
        elif op == 0xa3:
            t = ((sfr[0x83] << 8 | sfr[0x82]) + 1) & 65535; sfr[0x83] = t >> 8; sfr[0x82] = t & 255
        elif hi == 10 and lo >= 6:
            v = s.rd(b1); ln = 2
            if lo < 8: s.ir[s.ir[bank + (lo & 1)]] = v
            else: s.ir[bank + lo - 8] = v
        elif hi == 11 and lo >= 4:
            if lo == 4: x, y = A, b1
            elif lo == 5: x, y = A, s.rd(b1)
            elif lo < 8: x, y = s.ir[s.ir[bank + (lo & 1)]], b1
            else: x, y = s.ir[bank + lo - 8], b1
            sfr[0xd0] = (sfr[0xd0] & 127) | (128 if x < y else 0)
            s.pc = rel(b2, 3) if x != y else pc + 3; s.cyc += 6; return
        elif op == 0xc0: s.push(s.rd(b1)); ln = 2
        elif op == 0xd0: s.wr(b1, s.pop()); ln = 2
        elif op == 0xc4: sfr[0xe0] = (A << 4 | A >> 4) & 255
        elif hi == 12 and lo >= 5:
            if lo == 5: v = s.rd(b1); s.wr(b1, A); ln = 2
            elif lo < 8: i = s.ir[bank + (lo & 1)]; v = s.ir[i]; s.ir[i] = A
            else: v = s.ir[bank + lo - 8]; s.ir[bank + lo - 8] = A
            sfr[0xe0] = v
        elif op == 0xd4:
            t = A
            if (t & 15) > 9 or sfr[0xd0] & 0x40: t += 6
            if t > 0x9f or C: t += 0x60
            if t > 255: sfr[0xd0] |= 0x80
            sfr[0xe0] = t & 255
        elif op == 0xd5:
            v = (s.rd(b1, True) - 1) & 255; s.wr(b1, v); s.pc = rel(b2, 3) if v else pc + 3; s.cyc += 5; return
        elif op in (0xd6, 0xd7):
            i = s.ir[bank + (lo & 1)]; v = s.ir[i]; s.ir[i] = v & 0xf0 | A & 15; sfr[0xe0] = A & 0xf0 | v & 15
        elif hi == 13 and lo >= 8:
            v = (s.ir[bank + lo - 8] - 1) & 255; s.ir[bank + lo - 8] = v
            s.pc = rel(b1, 2) if v else pc + 2; s.cyc += 5; return
        elif op == 0xe0: sfr[0xe0] = s.x[sfr[0x83] << 8 | sfr[0x82]]; cy = 6
        elif op in (0xe2, 0xe3): sfr[0xe0] = s.x[sfr[0xf7] << 8 | s.ir[bank + (lo & 1)]]; cy = 6
        elif op == 0xe4: sfr[0xe0] = 0
        elif hi == 14 and lo >= 5: sfr[0xe0] = src(lo); ln = 2 if lo == 5 else 1
        elif op == 0xf0: s.x[sfr[0x83] << 8 | sfr[0x82]] = A; cy = 4
        elif op in (0xf2, 0xf3): s.x[sfr[0xf7] << 8 | s.ir[bank + (lo & 1)]] = A; cy = 4
        elif op == 0xf4: sfr[0xe0] = A ^ 255
        elif hi == 15 and lo >= 5:
            if lo == 5: s.wr(b1, A); ln = 2
            elif lo < 8: s.ir[s.ir[bank + (lo & 1)]] = A
            else: s.ir[bank + lo - 8] = A
        else:
            raise SystemExit('bad opcode %02x at %04x' % (op, pc))
        s.pc = (pc + ln) & 65535
        s.cyc += cy


def main():
    root = sys.argv[1]; d = sys.argv[2]
    h = open(root + '/src/platform/sh68f90a/sh68f90a.h', errors='replace').read()

    def sf(n):
        return int(re.search(r'SFR\(' + n + r',\s*(0x[0-9a-f]+)\)', h).group(1), 16)

    def bit(n):
        return 1 << int(re.search(r'#define\s+' + n + r'\s+\(1u?\s*<<\s*(\d+)\)', h).group(1))
    e = Emu(d)
    e.rdy = {sf('EP1CON'): bit('_IEP1RDY'), sf('EP2CON'): bit('_IEP2RDY')}
    e.cnt = {sf('EP1CON'): sf('IEP1CNT'), sf('EP2CON'): sf('IEP2CNT')}
    m = re.search(r'SFR\w*\(PWM00CON,\s*(0x[0-9a-fA-F]+)\)', h)
    e.pwmcon = int(m.group(1), 16) if m else None
    e.es0 = bit('_ES0')
    print('pwm00con', m and m.group(0), 'rdy', e.rdy, 'cnt', e.cnt)
    mt = e.adr('_matrix_task'); pk = e.adr('_process_key_state')
    for n in ('_matrix_task', '_process_key_state', '_indicators_task', '_console_task', '_main', '_indicators_start'):
        e.watch[e.adr(n)] = 0
    uds = e.adr('_usb_device_state')
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 3000000
    stage = 0; t0 = None
    while e.n < limit:
        e.step()
        if stage == 0 and e.watch[mt] >= 3:
            stage = 1; print('main loop reached at %.1f ms' % (e.cyc / 24000), 'uart', bytes(e.uart)[:60])
            # enumerate: SET_ADDRESS, SET_CONFIGURATION(1)
            e.usbq = [bytes([0, 5, 9, 0, 0, 0, 0, 0]), bytes([0, 9, 1, 0, 0, 0, 0, 0])]
            t0 = e.cyc
        if stage == 1 and e.cyc > t0 + 24000 * 20:
            print('usb_device_state', e.x[uds], 'press A (row3,col1)'); e.keys = {(3, 1)}; stage = 2; e.rep.clear(); t1 = e.cyc
        if stage == 2 and e.cyc > t1 + 24000 * 60:
            print('reports while held:', [('%.1fms' % ((c - t1) / 24000), ep, r.hex()) for c, ep, r in e.rep if r[:1] != b'\x07'][:6])
            e.keys = set(); stage = 3; e.rep.clear(); t1 = e.cyc
        if stage == 3 and e.cyc > t1 + 24000 * 60:
            print('reports on release:', [('%.1fms' % ((c - t1) / 24000), ep, r.hex()) for c, ep, r in e.rep if r[:1] != b'\x07'][:6]); break
    print('stage', stage, 'n', e.n, 'ms %.1f' % (e.cyc / 24000), 'pc %04x' % e.pc, 'isr', [i[0] for i in e.isr], 'max SP %02x' % e.max_sp)
    print('calls', {k: e.watch[e.adr(k)] for k in ('_matrix_task', '_process_key_state', '_indicators_task', '_console_task')})
    if e.pwm_n:
        print('pwm isr', e.pwm_n, 'avg us %.1f' % (e.pwm_time / e.pwm_n / 24), 'main share %.0f%%' % (100 - 100 * e.pwm_time / max(1, e.cyc - (t0 or 0))))
    mx = e.adr('_matrix')
    print('matrix', e.x[mx:mx + 17].hex(), 'prev', e.x[e.adr('_matrix_previous'):e.adr('_matrix_previous') + 17].hex())


if __name__ == '__main__':
    main()
