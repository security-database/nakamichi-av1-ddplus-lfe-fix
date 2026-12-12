#!/usr/bin/env python3
"""Build the Nakamichi AV1 "DD+ LFE fix" firmware from the official V1.52.02.65 .upg.

Usage:  python3 make_lfefix.py "Nakamichi AV1_v1_520265_20150330.upg"
Output: "Nakamichi AV1_v1_520265_LFEFIX.upg" next to the input file.

Patch: MCU address 0x080384C4, `movs r1,#1` (01 21) -> `movs r1,#0x11` (11 21).
Only one Intel HEX record of the MCU section changes (data byte + record checksum).
The script refuses any input other than the official file (SHA-256 check) and verifies the result.
"""
import hashlib, os, struct, sys

OFFICIAL_SHA256 = 'b133abd27c1e7e1d1992f0bab650ce9c2fe3dbdfccb313177ca44fcad9e9c397'
PATCHED_SHA256 = 'b82ee64e722795d1ce6b758887ed1897d7454ba2cdac47f49f04ef2fa3de4ce5'
ADDR, OLD, NEW = 0x080384C4, 0x01, 0x11
TABLE_KEY, SECTION_KEY = b'30201503', b'01503302'   # .upg XOR keys (header table / sections)


def xor(data, key):
    return bytes(b ^ key[i % 8] for i, b in enumerate(data))


def main(src):
    raw = bytearray(open(src, 'rb').read())
    if hashlib.sha256(raw).hexdigest() != OFFICIAL_SHA256:
        sys.exit('Input is not the official Nakamichi AV1 V1.52.02.65 .upg (SHA-256 mismatch).')

    table = xor(raw[0x40:0x340], TABLE_KEY)
    length, _, offset = struct.unpack_from('>III', table, 0x0A + 3 * 0x80)   # 4th section = MCU
    mcu = xor(raw[offset:offset + length], SECTION_KEY)

    lines = (':' + mcu.decode('ascii')).split('\n')      # first record lacks its ':'
    ext, patched = 0, 0
    for n, line in enumerate(lines):
        rec = line.strip()
        if not rec.startswith(':'):
            continue
        b = bytearray(bytes.fromhex(rec[1:]))
        count, addr, rtype = b[0], (b[1] << 8) | b[2], b[3]
        if rtype == 4:
            ext = (b[4] << 8 | b[5]) << 16
        elif rtype == 0 and ext + addr <= ADDR < ext + addr + count:
            k = 4 + ADDR - (ext + addr)
            if b[k] != OLD:
                sys.exit(f'Unexpected byte {b[k]:#04x} at {ADDR:#010x}')
            b[k] = NEW
            b[-1] = (-sum(b[:-1])) & 0xFF
            lines[n] = line.replace(rec, ':' + b.hex().upper())
            patched += 1
    if patched != 1:
        sys.exit('Patch location not found exactly once.')

    new_mcu = '\n'.join(lines)[1:].encode('ascii')
    assert len(new_mcu) == length
    raw[offset:offset + length] = xor(new_mcu, SECTION_KEY)

    if hashlib.sha256(raw).hexdigest() != PATCHED_SHA256:
        sys.exit('Result does not match the expected patched firmware; nothing written.')
    dst = os.path.join(os.path.dirname(os.path.abspath(src)), 'Nakamichi AV1_v1_520265_LFEFIX.upg')
    open(dst, 'wb').write(raw)
    print(f'OK -> {dst}\nSHA-256 {PATCHED_SHA256}')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
