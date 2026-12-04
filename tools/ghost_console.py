#!/usr/bin/env python3
# ghost_console.py - le o console de debug do SMK (report HID id 7) no Windows.
#
# O firmware SMK (build DEBUG) envia texto de debug como HID input reports com
# report id 7. No Windows o teclado aparece como varias coleccoes HID e nao se
# sabe de antemao qual entrega o report 7, entao este script abre TODAS as
# coleccoes do VID:PID e le de todas em paralelo (nao-bloqueante), ignorando as
# que derem erro. Imprime o payload dos reports id 7 (o dump de fantasmas:
# linhas "GHOST scans=... transients=..." e "rN: cM=K ...").
#
# Requisitos (Windows):  pip install hidapi
#
# Uso:
#   python tools/ghost_console.py            # VID:PID padrao do k552
#   python tools/ghost_console.py 1209:5552
#
import sys
import time

try:
    import hid
except ImportError:
    sys.exit("Falta a lib: rode  pip install hidapi")

REPORT_ID_CONSOLE = 7

def parse_vidpid(arg, default=(0x1209, 0x5552)):
    if not arg:
        return default
    try:
        v, p = arg.split(":")
        return int(v, 16), int(p, 16)
    except ValueError:
        sys.exit("formato invalido, use VID:PID  ex: 1209:5552")

def open_all(vid, pid):
    devs = []
    seen = set()
    for d in hid.enumerate(vid, pid):
        path = d["path"]
        if path in seen:
            continue
        seen.add(path)
        try:
            h = hid.device()
            h.open_path(path)
            h.set_nonblocking(True)
            devs.append((path, h))
        except Exception as e:
            print(f"[ghost_console] nao abriu {path}: {e}", flush=True)
    return devs

def main():
    vid, pid = parse_vidpid(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"[ghost_console] procurando {vid:04x}:{pid:04x} ...", flush=True)

    devs = []
    for _ in range(75):  # ~15s aguardando enumeracao
        devs = open_all(vid, pid)
        if devs:
            break
        time.sleep(0.2)
    if not devs:
        sys.exit(f"[ghost_console] nenhum HID {vid:04x}:{pid:04x} (DEBUG build gravado? cabo?)")

    for path, _ in devs:
        p = path.decode(errors="replace") if isinstance(path, bytes) else path
        print(f"[ghost_console] ouvindo {p}", flush=True)
    print("[ghost_console] digite/mash asd+lkj. Ctrl+C para sair.\n", flush=True)

    # so exibe linhas de diagnostico de fantasma; descarta o flood de KEY:/STACK
    def keep(line):
        return line.startswith("GHOST") or (len(line) >= 2 and line[0] == "r" and line[1].isdigit())

    devmap = {path: h for path, h in devs}
    line_buf = ""
    last_reenum = time.time()
    try:
        while True:
            got = False
            for path in list(devmap.keys()):
                h = devmap[path]
                try:
                    data = h.read(64)  # nao-bloqueante
                except OSError:
                    # coleccao caiu (ex.: re-enumeracao no boot). fecha e tenta
                    # reabrir; se falhar agora, sera re-enumerada abaixo.
                    try:
                        h.close()
                    except Exception:
                        pass
                    del devmap[path]
                    continue
                if not data:
                    continue
                got = True
                if data[0] != REPORT_ID_CONSOLE:
                    continue
                line_buf += "".join(chr(b) for b in data[1:] if b != 0)
                while "\n" in line_buf:
                    line, line_buf = line_buf.split("\n", 1)
                    line = line.rstrip("\r")
                    if keep(line):
                        print(line, flush=True)

            # NUNCA desiste: re-enumera periodicamente e reabre o que faltar.
            if (not devmap) or (time.time() - last_reenum > 1.0):
                last_reenum = time.time()
                for d in hid.enumerate(vid, pid):
                    p = d["path"]
                    if p in devmap:
                        continue
                    try:
                        nh = hid.device()
                        nh.open_path(p)
                        nh.set_nonblocking(True)
                        devmap[p] = nh
                    except Exception:
                        pass

            if not got:
                time.sleep(0.005)
    except KeyboardInterrupt:
        pass
    finally:
        for _, h in devs:
            try:
                h.close()
            except Exception:
                pass

if __name__ == "__main__":
    main()
