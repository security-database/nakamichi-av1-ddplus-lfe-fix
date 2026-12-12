#!/usr/bin/env python3
"""Decode DSP command traces (0x200038B5 bits 2/3) from an av1log .raw.hex capture.
Trace packet (type 0x2A, data[0] & 0x80): data[0] = 0x80 | dsp<<6 | (nchunk-1)<<3 | idx,
data[1:4] = timestamp (BE), data[4:] = little-endian 32-bit command words."""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from av1log import parse, fmt

def events(path):
    buf = bytearray()
    for line in open(path):
        ts, hx = line.split()
        b = bytes.fromhex(hx)
        buf += b[2:2 + b[0]]
        for ptype, seq, d, ok in parse(buf):
            if ptype == 0x2A and d and d[0] & 0x80:
                dsp = (d[0] >> 6) & 1
                words = [struct.unpack_from('<I', d, 4 + 4 * i)[0] for i in range((len(d) - 4) // 4)]
                yield ts, 'dsp', (dsp + 1, d[0], words)
            else:
                yield ts, 'log', fmt(ptype, d)

if __name__ == '__main__':
    for ts, kind, v in events(sys.argv[1]):
        if kind == 'dsp':
            dsp, h, w = v
            print(f'{ts} DSP{dsp} [{h:02x}] ' + ' '.join(f'{x:08x}' for x in w))
        elif not any(k in v for k in ('Mute,', 'Remute,', 'EC_EQ', '<0x31>', '<0x23> 01', '<0x32> 01')):
            print(f'{ts}      {v}')
