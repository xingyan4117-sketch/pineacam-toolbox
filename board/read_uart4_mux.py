#!/usr/bin/env python3
"""Read the two documented MaixCAM2 UART4 mux fields; never write pinctrl."""
import mmap
from pathlib import Path
import struct


def inspect_mux():
    if Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') != b'MaixCAM2':
        raise RuntimeError('requires MaixCAM2')
    base = 0x02302000
    with open('/dev/mem', 'rb', buffering=0) as fd, mmap.mmap(
            fd.fileno(), 4096, flags=mmap.MAP_SHARED, prot=mmap.PROT_READ, offset=base) as page:
        for pin, offset in [('A21', 0x90), ('A22', 0x9c)]:
            value, = struct.unpack_from('<I', page, offset)
            mux = (value >> 16) & 7
            print(f'{pin} 0x{base+offset:08X}=0x{value:08X} mux[18:16]={mux}')
            if mux != 1:
                raise RuntimeError(f'{pin} is not set to UART4')


if __name__ == '__main__':
    inspect_mux()
