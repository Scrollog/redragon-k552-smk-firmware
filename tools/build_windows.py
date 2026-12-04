"""Builds the firmware on Windows with Python and SDCC only (no Nix, Meson, Ninja or gcc).

Usage: python tools/build_windows.py                       (redragon-k552)
       python tools/build_windows.py nuphy-air60 --out build_nuphy
       python tools/build_windows.py --6kro               (without NKRO)

The result is <folder>/<keyboard>_default_smk.hex. It uses the same options and the same
file order as meson.build: when one changes, change the other.
Tested with SDCC 4.6.0 (https://sdcc.sourceforge.net/).
"""
import argparse
import math
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')

# keyboard: (VID, PID, has radio, LED (rows, columns, centre x2, centre y2))
KEYBOARDS = {
    'example': ('0x258a', '0xdead', False, None),
    'nuphy-air60': ('0x1209', '0x5552', True, (5, 16, 13, 4)),
    'eyooso-z11': ('0x258a', '0x002a', False, (5, 14, 13, 4)),
    'redragon-k552': ('0x1209', '0x5552', True, (6, 17, 16, 5)),
}
SMK = ['main.c'] + ['smk/%s.c' % n for n in 'host matrix report keyboard console settings'.split()]
PLATFORM = ['platform/sh68f90a/%s.c' % n for n in 'clock delay flash isp ldo pwm uart usb stack'.split()]
RADIO = ['platform/bb_spi.c', 'platform/bk3632/rf_controller.c']
USER = ['user/%s.c' % n for n in ('user_init layout_process_record indicators_start indicators_task '
                                  'indicators_pre_update indicators_update_step indicators_post_update').split()]
USER += ['kb/%s.c' % n for n in 'kb_init kb_process_record kb_update_switches kb_update'.split()]
BASE_INC = ['.', 'src', 'src/smk', 'src/kb', 'src/user', 'src/keyboards']


def find_sdcc():
    exe = shutil.which('sdcc')
    for p in [os.path.dirname(exe) if exe else '', r'C:\Program Files\SDCC\bin', r'C:\Program Files (x86)\SDCC\bin']:
        if p and os.path.exists(os.path.join(p, 'sdcc.exe' if os.name == 'nt' else 'sdcc')):
            return p
    sys.exit('SDCC not found. Install it from https://sdcc.sourceforge.net/')


def geometry(rows, cols, cx2, cy2, led_map):
    """Same result as utils/led_geometry_gen.c."""
    phys = [list(range(cols)) for _ in range(rows)]
    if os.path.exists(led_map):
        n = [int(x) for x in open(led_map).read().split()]
        for r, c, v in zip(n[0::3], n[1::3], n[2::3]):
            phys[r][c] = v
    dist = [[math.isqrt((2 * phys[r][c] - cx2) ** 2 + (2 * r - cy2) ** 2) for c in range(cols)] for r in range(rows)]
    top = max(1, max(map(max, dist)))
    lst = lambda v: '{' + ', '.join(map(str, v)) + '}'
    return ('#pragma once\n#define LED_GEOMETRY_ROWS %d\n#define LED_GEOMETRY_COLS %d\n' % (rows, cols)
            + 'static const __code uint8_t radial_index[%d][%d] = {\n' % (rows, cols)
            + ''.join('    %s,\n' % lst([d * 255 // top for d in row]) for row in dist) + '};\n'
            + 'static const __code uint8_t col_hue[%d] = %s;\n' % (cols, lst([(c << 8) // cols for c in range(cols)]))
            + 'static const __code uint8_t row_hue[%d] = %s;\n' % (rows, lst([(r << 8) // rows for r in range(rows)])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('keyboard', nargs='?', default='redragon-k552', choices=sorted(KEYBOARDS))
    ap.add_argument('--out', help='output folder (default: build_<keyboard>)')
    ap.add_argument('--6kro', dest='sixkro', action='store_true')
    a = ap.parse_args()
    kb = a.keyboard
    vid, pid, radio, leds = KEYBOARDS[kb]
    out = os.path.abspath(a.out or os.path.join(ROOT, 'build_' + kb))
    objdir, libdir = os.path.join(out, 'obj'), os.path.join(out, 'lib')
    os.makedirs(objdir, exist_ok=True)
    os.makedirs(libdir, exist_ok=True)
    sdcc = find_sdcc()
    env = dict(os.environ, PATH=sdcc + os.pathsep + os.environ['PATH'])

    def run(cmd, **kw):
        r = subprocess.run([os.path.join(sdcc, cmd[0])] + cmd[1:], env=env, **kw)
        if r.returncode:
            sys.exit('FAILED: ' + ' '.join(cmd))
        return r

    base = ['--Werror', '--std-c23', '-mmcs51', '--model-small', '--xram-size', '0x1000', '--xram-loc', '0x0000',
            '--code-size', '0xe600', '--opt-code-speed', '--out-fmt-ihx', '-DSMK_VERSION=alpha']
    if not a.sixkro:
        base.append('-DNKRO_ENABLE=1')
    base.append('-DDEBUG=1')
    inc = lambda dirs: ['-I' + os.path.join(ROOT, d) for d in dirs]

    kbdir, layout = 'keyboards/' + kb, 'keyboards/%s/layouts/default' % kb
    dirs = BASE_INC + ['src/platform/sh68f90a']
    args = base + ['-DFREQ_SYS=24000000', '-DWATCHDOG_ENABLE=1', '-DUSB_VID=' + vid, '-DUSB_PID=' + pid]
    files = SMK + PLATFORM
    if radio:
        files = files + RADIO
        dirs += ['src/platform/bk3632', 'src/platform']
        args.append('-DRF_ENABLED=1')
    dirs += ['src/' + kbdir, 'src/' + layout]
    if leds:
        name = kb + '_default_led_geometry.h'
        with open(os.path.join(out, name), 'w', newline='\n') as f:
            f.write(geometry(*leds, os.path.join(SRC, kbdir, 'led.map')))
        args += ['-DLED_GEOMETRY_HEADER="%s"' % name, '-I' + out]
    args += inc(dirs)
    files = files + [f for f in [kbdir + '/user_matrix.c', kbdir + '/user_init.c', kbdir + '/kb.c',
                                 layout + '/indicators.c', layout + '/layout.c', kbdir + '/app.c']
                     if os.path.exists(os.path.join(SRC, f))]

    def build(src, opts, folder):
        o = os.path.join(folder, os.path.basename(src)[:-2] + '.rel')
        run(['sdcc'] + opts + ['-c', os.path.join(SRC, src), '-o', o])
        return o

    user = [build(f, base + inc(BASE_INC), libdir) for f in USER]
    lib = os.path.join(out, 'user.lib')
    if os.path.exists(lib):
        os.remove(lib)
    run(['sdar', '-rc', lib] + user)
    rels = [build(f, args, objdir) for f in files]
    ihx = os.path.join(out, kb + '_default_smk.ihx')
    run(['sdcc'] + args + rels + ['-o', ihx, '-l' + lib])
    hexa = ihx[:-3] + 'hex'
    with open(hexa, 'wb') as f:
        f.write(run(['packihx', ihx], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout)
    print('OK:', hexa)


main()
