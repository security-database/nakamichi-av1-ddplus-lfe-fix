#!/usr/bin/env python3
"""Nakamichi AV1 — whitelisted host commands over the vendor HID bridge.

DRY-RUN BY DEFAULT: prints the exact HID report. Sending needs --send AND typing the
command name at the prompt. Only the frames below exist; there is no generic "raw" mode.

Frame (from Upgrade.exe 0x421820 / 0x42c770, matches device->host traffic):
    FA | (src<<4 | dst) | seq | len | data[len] | sum8(FA..data) | F5      PC = 0xA, main MCU = 0x2
HID output report: [0x00 report-id][n][0x40 | cnt&0x3F][frame ...] padded to 65 bytes.

MCU handlers (V1.52.02.65 image):
    05 0B                 -> reply 05 12 <version strings>          (0x0802A728)
    05 2F 1D v0 m0 v1 m1  -> 0x200038B4 = old&~m0 | v0&m0            (0x0802DC56)
                             0x200038B5 = old&~m1 | v1&m1 (m1&0x1F)
                             0x20002FE8 = 0x200038B5 & 2   (unmutes debug channels)
                             reply 05 2F FF 34 <38 71> <38B4> <38B5>  RAM only, lost at power-off.
"""
import argparse, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from av1log import VID, PID, parse, fmt

COMMANDS = {
    'version':    (bytes([0x05, 0x0B]),                         'read firmware version (same frame as the official flasher)'),
    'flags-read': (bytes([0x05, 0x2F, 0x1D, 0, 0, 0, 0]),       'read debug flags (0x1D with all masks = 0: no change)'),
    'debug-on':   (bytes([0x05, 0x2F, 0x1D, 0, 0, 0x02, 0x02]), 'set bit1 of 0x200038B5 (RAM) -> unmute hidden debug channels'),
    'debug-off':  (bytes([0x05, 0x2F, 0x1D, 0, 0, 0x00, 0x02]), 'clear bit1 of 0x200038B5 (RAM)'),
    # bits 2/3 of 0x200038B5: copy every DSP1/DSP2 command into 0x20005334 and dump it to the PC (0x0802FFF0)
    'dsptrace-on':  (bytes([0x05, 0x2F, 0x1D, 0, 0, 0x0E, 0x0E]), 'RAM: bus mirror + DSP1/DSP2 command trace on (bits 1,2,3)'),
    'dsptrace-off': (bytes([0x05, 0x2F, 0x1D, 0, 0, 0x00, 0x0E]), 'RAM: bus mirror + DSP1/DSP2 command trace off'),
}
DST_MCU, SRC_PC = 0x2, 0xA


def frame(data, seq):
    f = bytes([0xFA, (SRC_PC << 4) | DST_MCU, seq & 0xFF, len(data)]) + data
    return f + bytes([sum(f) & 0xFF, 0xF5])


def report(fr, cnt):
    assert len(fr) <= 62
    return bytes([0x00, len(fr), 0x40 | (cnt & 0x3F)]) + fr + bytes(62 - len(fr))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=COMMANDS)
    ap.add_argument('--send', action='store_true', help='actually send (asks for confirmation)')
    ap.add_argument('--wait', type=float, default=2.0, help='seconds to listen for the reply')
    a = ap.parse_args()

    data, desc = COMMANDS[a.cmd]
    seq = int(time.time()) & 0xFF
    fr = frame(data, seq)
    rpt = report(fr, seq)
    print(f'# {a.cmd}: {desc}')
    print(f'# frame : {fr.hex(" ")}')
    print(f'# report: {rpt[:3 + len(fr)].hex(" ")} (+{62 - len(fr)} zero pad)')
    if not a.send:
        print('# dry-run: nothing sent')
        return
    if input(f'Type "{a.cmd}" to send this frame to the AV1: ').strip() != a.cmd:
        print('aborted'); return

    import hid, datetime
    h = hid.device(); h.open(VID, PID)
    os.makedirs('logs', exist_ok=True)
    log = open(os.path.join('logs', 'av1cmd.log'), 'a', buffering=1)
    log.write(f'{datetime.datetime.now().isoformat()} SEND {a.cmd} {rpt.hex()}\n')
    n = h.write(list(rpt))
    print(f'# wrote {n} bytes; listening {a.wait}s')
    buf, t0, last = bytearray(), time.time(), None
    while time.time() - t0 < a.wait:
        r = h.read(64, 200)
        if not r or r[0] == 0 or r[0] > 62 or r[1] == last:
            continue
        last = r[1]
        buf += bytes(r[2:2 + r[0]])
        for ptype, s, d, ok in parse(buf):
            line = f'<{ptype:#04x}> [{s:3d}]{"" if ok else " BADSUM"} {fmt(ptype, d)}'
            if ptype == 0x2A and d[:2] in (b'\x05\x12', b'\x05\x2f'):
                line = f'>>> REPLY <{ptype:#04x}> [{s:3d}] {d.hex(" ")}  ascii={d[2:].decode("latin1")!r}'
            print(line)
            log.write(f'{datetime.datetime.now().isoformat()} RECV {line}\n')
    h.close()


if __name__ == '__main__':
    main()
