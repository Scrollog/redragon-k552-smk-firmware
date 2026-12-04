#!/usr/bin/env python3
# ghost_console.py - reads the SMK debug console (HID report id 7) on Windows.
#
# The SMK firmware (DEBUG build) sends debug text as HID input reports with
# report id 7. On Windows the keyboard shows up as several HID collections and it is
# not known in advance which one delivers report 7, so this script opens ALL the
# collections of the VID:PID and reads them in parallel (non-blocking), ignoring the
# ones that fail. Prints the payload of id 7 reports (the ghost dump:
# lines "GHOST scans=... transients=..." and "rN: cM=K ...").
#
# Requirements (Windows):  pip install hidapi
#
# Usage:
#   python tools/ghost_console.py            # default k552 VID:PID
#   python tools/ghost_console.py 1209:5552
#
import sys
import time

try:
    import hid
except ImportError:
    sys.exit("Missing library: run  pip install hidapi")

REPORT_ID_CONSOLE = 7

def parse_vidpid(arg, default=(0x1209, 0x5552)):
    if not arg:
        return default
    try:
        v, p = arg.split(":")
        return int(v, 16), int(p, 16)
    except ValueError:
        sys.exit("invalid format, use VID:PID  e.g. 1209:5552")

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
            print(f"[ghost_console] could not open {path}: {e}", flush=True)
    return devs

def main():
    vid, pid = parse_vidpid(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"[ghost_console] looking for {vid:04x}:{pid:04x} ...", flush=True)

    devs = []
    for _ in range(75):  # ~15s waiting for enumeration
        devs = open_all(vid, pid)
        if devs:
            break
        time.sleep(0.2)
    if not devs:
        sys.exit(f"[ghost_console] no HID {vid:04x}:{pid:04x} (DEBUG build flashed? cable?)")

    for path, _ in devs:
        p = path.decode(errors="replace") if isinstance(path, bytes) else path
        print(f"[ghost_console] listening to {p}", flush=True)
    print("[ghost_console] type/mash asd+lkj. Ctrl+C to quit.\n", flush=True)

    # show only ghost diagnostic lines; drop the KEY:/STACK flood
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
                    data = h.read(64)  # non-blocking
                except OSError:
                    # collection dropped (e.g. re-enumeration at boot). close it and try
                    # to reopen; if it fails now, it is re-enumerated below.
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

            # NEVER gives up: re-enumerates periodically and reopens what is missing.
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
