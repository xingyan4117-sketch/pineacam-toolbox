#!/usr/bin/env python3
"""Capture a finite raw UART4 boot window. Never write to the serial port."""
import datetime
import fcntl
import glob
import os
import select
import termios as t
import time

from tools_server import check_owner

DEVICE = '/dev/ttyS4'


def report(*args):
    print(datetime.datetime.now().astimezone().isoformat(), *args, flush=True)


def serial():
    with open('/proc/tty/driver/serial') as src:
        report(next(s.strip() for s in src if s.startswith('4:')))
    owners = [p for p in glob.glob('/proc/[0-9]*/fd/*') if os.path.realpath(p) == DEVICE]
    report('holders', owners)
    return owners


def capture():
    check_owner(DEVICE)
    serial()
    fd = os.open(DEVICE, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.ioctl(fd, t.TIOCEXCL)
        attrs = t.tcgetattr(fd)
        attrs[:6] = [0, 0, t.CS8 | t.CLOCAL | t.CREAD, 0, t.B115200, t.B115200]
        attrs[6][t.VMIN] = attrs[6][t.VTIME] = 0
        t.tcsetattr(fd, t.TCSANOW, attrs)
        t.tcflush(fd, t.TCIFLUSH)
        if serial() != [f'/proc/{os.getpid()}/fd/{fd}']:
            raise RuntimeError('UART ownership changed')
        report('READY O_RDONLY 115200 8N1', t.tcgetattr(fd)[:6])
        data = bytearray()
        end = time.monotonic() + 12
        while len(data) < 4096:
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                break
            block = os.read(fd, 4096 - len(data))
            if not block:
                raise OSError('disconnected')
            report(len(block), block.hex().upper(), repr(block))
            data.extend(block)
        report('total', len(data), 'hex', data.hex().upper(), 'ascii', repr(bytes(data)))
        serial()
    finally:
        os.close(fd)
    serial()


if __name__ == '__main__':
    capture()
