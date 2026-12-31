"""Test-only vectors. No physical ports."""
import binascii
import os
import shutil
import struct
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from board import agv_protocol as proto, tools_server as server
from app.toolbox_console import main as ui


def vector(seq=0, status=0, count=1, version=1):
    p = struct.pack('<BBBI', version, seq, status, count)
    return b'\x5a\xa5' + p + struct.pack('<H', binascii.crc_hqx(p, 65535)) + b'\xa5'


class Offline(unittest.TestCase):
    def test_strict_ack(self):
        a = bytes.fromhex('5AA5010000010000001B3FA5')
        self.assertEqual(a, vector())
        self.assertTrue(proto.parse_ack(a, 0, 0, 'stop')['acceptance'])
        for bad in (a[:-1], a+b'x', b'x'+a[1:], a[:-1]+b'x', a[:9]+b'xx'+a[-1:],
                    vector(version=2), vector(seq=255), vector(count=0),
                    *(vector(status=i) for i in [1, 2, 3, 4])):
            with self.assertRaises(ValueError):
                proto.parse_ack(bad, 0, 0, 'stop')
        with self.assertRaises(ValueError):
            proto.parse_ack(a, 0, 0, 'forward')

    def test_split_rejected_stale_and_extra(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'AGV_LOG_PATH': d+'/log'}, clear=True):
            port = Mock()
            port.write.return_value = 17
            port.read.side_effect = [vector()[:5], vector()[5:], vector(1,3,2), vector(2,0,2),
                                     vector(3,0,3)+b'extra']
            link = server.AgvLink(test_transport=port)
            for i, action in enumerate(['stop','forward','stop','stop']):
                result = link.command({'action':action})
                self.assertIsNone(result['vehicle_motion'])
                self.assertIsNone(result['wire_tx'])
                if i < 2:
                    self.assertTrue(result['peer_received'])
                    self.assertEqual(result['peer_ack']['acceptance'], i == 0)
                    self.assertIn('OK' if not i else 'REJECTED', ui.ack_label(result))
                else:
                    self.assertIsNone(result['peer_ack'])
                    self.assertIsNone(result['peer_received'])
                    self.assertTrue(result['ack_error'])
            self.assertEqual(result['rx_raw'], (vector(3,0,3)+b'extra').hex().upper())
            port.read.side_effect = None
            port.read.return_value = b''
            self.assertEqual(ui.ack_label(link.status()), 'NO PEER ACK')

    def test_pairing(self):
        for key, value in [('PORT','1'),('DEVICE','/dev/ttyS2'),('TX_PIN','B0'),
                           ('RX_PIN','B1'),('TX_FUNCTION','UART2_TX'),('BAUD','9600')]:
            with patch.dict(os.environ, {'AGV_UART_'+key:value}, clear=True), self.assertRaises(ValueError):
                server.AgvLink()
        for n in ('2','4'):
            with patch.dict(os.environ, {'AGV_UART_PORT':n}, clear=True):
                state = server.AgvLink().status()
                self.assertEqual(state['rx_function'], 'UART'+n+'_RX')
                self.assertIn('UART'+n+' /dev/ttyS'+n, ui.link_label(state,''))

    def test_posix_no_device(self):
        f = Mock(LOCK_NB=1, LOCK_EX=2)
        t = Mock(CS8=1, CLOCAL=2, CREAD=4, B115200=9, VMIN=0, VTIME=1)
        t.tcgetattr.return_value = [99]*6 + [[1,1]]
        with patch.dict(sys.modules, {'termios':t,'fcntl':f,'maix':None}), patch.object(server,'check_owner'), \
             patch.object(os,'O_NOCTTY',1,create=True), patch.object(os,'O_NONBLOCK',2,create=True), \
             patch.object(os,'open',return_value=42), patch.object(os,'close') as close, \
             patch.object(server.select,'select',return_value=([42],[],[])), patch.object(os,'read',return_value=b'ab'):
            port = server.PosixPort('/dev/ttyS4')
            f.ioctl.assert_called_once_with(42,t.TIOCEXCL)
            t.tcsetattr.assert_called_once_with(42,t.TCSANOW,[0,0,7,0,9,9,[0,0]])
            t.tcflush.assert_called_once_with(42, t.TCIFLUSH)
            self.assertEqual(port.read(64,20), b'ab')
            port.close()
            f.flock.side_effect = OSError('busy')
            with self.assertRaises(OSError):
                server.PosixPort('/dev/ttyS4')
            self.assertEqual(close.call_count,2)

    def test_other_owner_after_open_blocks_write_and_status_read(self):
        port = server.PosixPort.__new__(server.PosixPort)
        port.fd, port.device = 42, '/dev/ttyS4'
        with patch.object(server, 'check_owner', side_effect=OSError('busy')) as check, \
             patch.object(os, 'write') as write, patch.object(server.select, 'select') as select:
            with self.assertRaisesRegex(OSError, 'busy'):
                port.write(b'never sent')
            check.assert_called_once_with('/dev/ttyS4', 42)
            with self.assertRaisesRegex(OSError, 'busy'):
                port.read(64, 0)
            write.assert_not_called()
            select.assert_not_called()

    @unittest.skipUnless(shutil.which('gcc'), 'requires native gcc')
    def test_lcd_receives_whole_frames(self):
        root = Path(__file__).resolve().parents[1]
        fw = root / 'firmware/mc02_bench'
        actions = [('stop', 'OK STOP'), ('forward', 'REJECT FWD'), ('estop', 'REJECT ESTOP'),
                   ('left', 'REJECT LEFT'), ('right', 'REJECT RIGHT'), ('backward', 'REJECT BACK')]
        frames = [proto.frame_for_action(name, seq).encode()[0]
                  for seq, (name, _) in enumerate(actions, 250)]
        bad = bytearray(frames[0])
        bad[14] ^= 1
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / 'screen.exe'
            subprocess.run(['gcc', '-Wall', '-Werror', '-I', fw, fw/'protocol.c', fw/'layout.c',
                            root/'tests/screen.c', '-o', exe], check=True)
            raw = b''.join([*frames, bad]).hex(' ')
            rows = subprocess.check_output([exe], text=True, input=raw).splitlines()
        self.assertEqual(len(rows), 90)
        self.assertTrue(all(len(row) == 20 for row in rows))
        self.assertEqual(rows[0].strip(), 'AGV BENCH V4')
        self.assertEqual(rows[1].strip(), 'WAIT RX')
        for i, ((_, summary), frame) in enumerate(zip(actions, frames), 1):
            page = rows[10*i:10*i+10]
            self.assertEqual(page[1].split(), ['RX', *summary.split(), 'S%d' % frame[3]])
            self.assertEqual(page[2].strip(), 'T%02X F%02X CRC OK 17B' % (frame[4], frame[12]))
            self.assertEqual([row.strip() for row in page[3:6]],
                             [frame[j:j+6].hex(' ').upper() for j in (0, 6, 12)])
            self.assertEqual(page[6].split(), ['RX', str(i), 'ACK', str(i)])
            self.assertEqual(page[7].split(), ['ACC', '1', 'REJ', str(i-1)])
        self.assertEqual(rows[71:78], rows[61:68])  # Bad CRC cannot replace the last frame.
        self.assertEqual(rows[79].split()[:2], ['ERR', '1'])
        self.assertEqual(rows[86:], ['RX 999999  ACK++++++', 'ACC++++++  REJ++++++',
                                     'PE2HF999999 R++++++ ', 'ERR++++++  UP++++++S'])

    @unittest.skipUnless(shutil.which('gcc'), 'requires native gcc')
    def test_native_bench(self):
        source = Path(__file__).resolve().parents[1]/'firmware/mc02_bench/protocol.c'
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d)/'parser.exe'
            helper = Path(__file__).with_name('sink.c')
            subprocess.run(['gcc','-Wall','-Werror',str(source),str(helper),'-o',str(exe)],check=True)
            stream, expected = [], []
            for i, action in enumerate(('stop','estop','left','right','forward','backward')):
                stream.extend(proto.frame_for_action(action,i).encode()[0])
                expected.append(vector(i,3 if i else 0,i+1))
            stop = proto.Frame(0).encode()[0]
            stream.extend([*stop[:6],256,*stop[6:]])
            stream.extend(stop[:14]+b'xxZ'+stop[:-1]+b'!')
            stream.extend(b'xx\xa5'+stop[:8]+stop+stop)
            expected.extend([vector(count=7),vector(count=8)])
            for pos,value in [(2,2),(4,5),(6,20),(8,20),(10,20),(11,21),(12,16),(13,1),(4,4)]:
                bad=bytearray(stop)
                bad[pos]=value
                bad[14:16]=struct.pack('<H',binascii.crc_hqx(bad[2:14],65535))
                stream.extend(bad)
                expected.append(vector(0,1 if pos==2 else 2,8))
            results = subprocess.check_output([str(exe)],text=True,input=' '.join('%x'%n for n in stream))
            actual = list(map(bytes.fromhex,results.splitlines()))
            self.assertEqual(actual,expected)
            self.assertTrue(proto.parse_ack(actual[0],0,0,'stop')['acceptance'])
            self.assertFalse(proto.parse_ack(actual[1],1,1,'estop')['acceptance'])
