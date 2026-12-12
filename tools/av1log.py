#!/usr/bin/env python3
"""Nakamichi AV1 (ToneWinner AD-7100HD II / "AD9300HD Receiver") — passive debug-log listener.

STRICTLY READ-ONLY: opens the vendor HID interface (VID 0x10C4 / PID 0x1C02) and only
reads input reports. It never sends output or feature reports to the device.

Wire format (reverse-engineered from captures):
  HID input report, 64 bytes:  [nvalid][rpt_seq][payload ... nvalid bytes]
  Stream packets (may span reports):
      FA | type | seq | len | data[len] | sum8(FA..data) | F5
  type 0x2A = text; data[0] = chan (0x05 = printf debug "mmm:ss.mmm message")
  type 0x21 = binary status/command packet (shown as hex).
"""
import argparse, datetime, os, sys, time
import hid

VID, PID = 0x10C4, 0x1C02


class ReadOnlyHid:
    """Wrapper exposing only read; any write attempt raises."""
    def __init__(self):
        self._h = hid.device()
        self._h.open(VID, PID)
        self.manufacturer = self._h.get_manufacturer_string()
        self.product = self._h.get_product_string()
        self.serial = self._h.get_serial_number_string()

    def read(self, timeout_ms):
        return self._h.read(64, timeout_ms)

    def close(self):
        self._h.close()

    def __getattr__(self, name):
        raise PermissionError(f"av1log is read-only: '{name}' refused")


def parse(buf):
    """Extract complete packets from bytearray buf (consumed in place). Yields (type, seq, data, ok)."""
    while True:
        i = buf.find(b'\xfa')
        if i < 0:
            del buf[:max(0, len(buf) - 1)]
            return
        del buf[:i]
        if len(buf) < 4:
            return
        n = buf[3]
        total = 4 + n + 2
        if len(buf) < total:
            return
        pkt = bytes(buf[:total])
        ok = (sum(pkt[:4 + n]) & 0xFF) == pkt[4 + n] and pkt[5 + n] == 0xF5
        if not ok and pkt[1] not in (0x2A, 0x21):
            del buf[:1]  # stray 0xFA, resync
            continue
        del buf[:total if ok else 1]
        yield pkt[1], pkt[2], pkt[4:4 + n], ok


def fmt(ptype, data):
    if ptype == 0x2A and data[:1] == b'\x05':
        return data[1:].decode('latin1').rstrip('\r\n\x00')
    return f'<{ptype:#04x}> {data.hex(" ")}'


def replay(path, quiet):
    """Re-decode a .raw.hex capture offline."""
    buf = bytearray()
    for line in open(path):
        ts, hx = line.split()
        b = bytes.fromhex(hx)
        buf += b[2:2 + b[0]]
        for ptype, seq, data, ok in parse(buf):
            msg = fmt(ptype, data)
            if not (quiet and ('Mute,' in msg or 'Remute,' in msg)):
                print(f'{ts} [{seq:3d}]{"" if ok else " BADSUM"} {msg}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-o', '--outdir', default='logs', help='output folder (default: ./logs)')
    ap.add_argument('-t', '--tag', default='session', help='label in file name (e.g. dts, ddplus)')
    ap.add_argument('-d', '--duration', type=float, default=0, help='seconds (0 = until Ctrl-C)')
    ap.add_argument('-q', '--quiet-mute', action='store_true', help='hide periodic Mute/Remute lines on stdout')
    ap.add_argument('--replay', metavar='RAW_HEX', help='decode a .raw.hex capture offline (no device access)')
    a = ap.parse_args()
    if a.replay:
        return replay(a.replay, a.quiet_mute)

    os.makedirs(a.outdir, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    base = os.path.join(a.outdir, f'av1-{a.tag}-{stamp}')
    txt, raw = open(base + '.log', 'w', buffering=1), open(base + '.raw.hex', 'w', buffering=1)
    dev = ReadOnlyHid()
    hdr = f'# {dev.manufacturer} / {dev.product} / {dev.serial}  started {stamp}  tag={a.tag}'
    print(hdr, file=txt); print(hdr, file=sys.stderr); print(f'# -> {base}.log', file=sys.stderr)

    buf, last_rseq, t0 = bytearray(), None, time.time()
    stats = dict(reports=0, packets=0, bad=0)
    try:
        while not a.duration or time.time() - t0 < a.duration:
            r = dev.read(200)
            if not r:
                continue
            now = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
            b = bytes(r)
            n = b[0]
            if n == 0 or n > 62:
                continue
            if last_rseq is not None and b[1] == last_rseq:
                continue  # duplicate report
            last_rseq = b[1]
            stats['reports'] += 1
            raw.write(f'{now} {b[:2 + n].hex()}\n')
            buf += b[2:2 + n]
            for ptype, seq, data, ok in parse(buf):
                stats['packets'] += 1
                if not ok:
                    stats['bad'] += 1
                msg = fmt(ptype, data)
                line = f'{now} [{seq:3d}]{"" if ok else " BADSUM"} {msg}'
                txt.write(line + '\n')
                if not (a.quiet_mute and ('Mute,' in msg or 'Remute,' in msg)):
                    print(line, flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
        print(f'# stats {stats}', file=txt); print(f'# stats {stats}', file=sys.stderr)


if __name__ == '__main__':
    main()
