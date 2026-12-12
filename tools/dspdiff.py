#!/usr/bin/env python3
"""Diff DSP command (addr->value) maps between two line ranges of a dsptrace-decoded file."""
import re, sys
L = open(sys.argv[1]).read().splitlines()
def seg(a, b):
    d = {1: {}, 2: {}}
    for l in L[a - 1:b]:
        m = re.match(r'\S+ DSP(\d) \[(..)\] (.*)', l)
        if not m:
            continue
        dsp = int(m.group(1)); w = [int(x, 16) for x in m.group(3).split()]
        if w and (w[0] >> 16) in (0xdb06,):
            d[dsp][f'{w[0]:08x}+blk'] = ' '.join(f'{x:08x}' for x in w[1:]); continue
        for i in range(0, len(w), 2):
            d[dsp][f'{w[i]:08x}'] = f'{w[i+1]:08x}' if i + 1 < len(w) else 'read'
    return d
A = seg(*map(int, sys.argv[2].split('-'))); Bm = seg(*map(int, sys.argv[3].split('-')))
for dsp in (1, 2):
    print(f'===== DSP{dsp}')
    for k in sorted(set(A[dsp]) | set(Bm[dsp])):
        a, b = A[dsp].get(k, '-'), Bm[dsp].get(k, '-')
        if a != b:
            print(f'  {k}: {sys.argv[4] if len(sys.argv)>4 else "A"}={a}  {sys.argv[5] if len(sys.argv)>5 else "B"}={b}')
