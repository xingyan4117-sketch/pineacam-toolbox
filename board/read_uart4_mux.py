#!/usr/bin/env python3
"""Read MaixCAM2 UART4 pad muxes, with optional UART2 reference. No writes."""
import argparse
import mmap
from pathlib import Path
import struct


# MaixCDK maixcam2/maix_pinmap.cpp: mux[18:16], GPIO=6 on all four pads.
def inspect_mux(compare=False):
    if Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') != b'MaixCAM2':
        raise RuntimeError('requires MaixCAM2')
    pads = [('A21', 0x02302090, 'UART4_TX', 1), ('A22', 0x0230209C, 'UART4_RX', 1)]
    if compare:
        pads.extend([('B0', 0x0230406C, 'UART2_TX', 0), ('B1', 0x02304078, 'UART2_RX', 0)])
    mismatches = []
    with open('/dev/mem', 'rb', buffering=0) as fd:
        for pin, address, function, expected in pads:
            offset = address % mmap.PAGESIZE
            with mmap.mmap(fd.fileno(), mmap.PAGESIZE, flags=mmap.MAP_SHARED,
                           prot=mmap.PROT_READ, offset=address-offset) as page:
                value, = struct.unpack_from('<I', page, offset)
            mux = (value >> 16) & 7
            print(f'{pin} 0x{address:08X}=0x{value:08X} mux[18:16]={mux} {function} expects {expected}')
            if mux != expected and function.startswith('UART4'):
                mismatches.append(pin)
    if mismatches:
        raise RuntimeError(f'not set to UART4: {mismatches}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', action='store_true', help='also read B0/B1 (informational only)')
    inspect_mux(parser.parse_args().compare)
