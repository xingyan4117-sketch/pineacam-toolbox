"""Frozen downlink vectors, independent of MaixPy and any UART."""
import binascii
import struct
import unittest

from board.agv_protocol import Frame, crc16_ccitt_false, frame_for_action, next_seq


class ProtocolTest(unittest.TestCase):
    def test_crc_standard_vector(self):
        self.assertEqual(crc16_ccitt_false(b"123456789"), 0x29B1)
        self.assertEqual(crc16_ccitt_false(b""), 0xFFFF)

    def test_complete_vector_and_crc_little_endian(self):
        wire, text = frame_for_action("forward", 0).encode()
        self.assertEqual(text, "A55A010001960000000000000600ABF45A")
        self.assertEqual(wire, bytes.fromhex(text))
        self.assertEqual(wire[14:16], b"\xab\xf4")

    def test_actions_and_crc_coverage(self):
        vectors = {
            "forward": (1, 150, 0, 0, 0, 6),
            "backward": (1, -150, 0, 0, 0, 6),
            "left": (1, 0, 0, 500, 0, 6),
            "right": (1, 0, 0, -500, 0, 6),
            "stop": (1, 0, 0, 0, 0, 6),
            "estop": (4, 0, 0, 0, 0, 3),
        }
        for action, fields in vectors.items():
            with self.subTest(action=action):
                wire, text = frame_for_action(action, 0xF1).encode()
                self.assertIsInstance(wire, bytes)
                self.assertEqual(len(wire), 17)
                self.assertEqual(wire[:4], b"\xa5\x5a\x01\xf1")
                self.assertEqual(struct.unpack("<BhhhBB", wire[4:13]), fields)
                self.assertEqual(wire[13], 0)
                self.assertEqual(wire[16], 0x5A)
                self.assertEqual(int.from_bytes(wire[14:16], "little"), binascii.crc_hqx(wire[2:14], 0xFFFF))
                self.assertEqual(bytes.fromhex(text), wire)

    def test_limits_and_signed_byte_order(self):
        for sign in (1, -1):
            fields = (3000 * sign, -3000 * sign, 3140 * sign, 20, 15)
            wire, _ = Frame(255, 1, *fields).encode()
            self.assertEqual(wire[5:13], struct.pack("<hhhBB", *fields))
        self.assertEqual(next_seq(254), 255)
        self.assertEqual(next_seq(255), 0)
        self.assertEqual(next_seq(0), 1)

    def test_invalid_fields_are_rejected_not_wrapped(self):
        invalid = {"seq": (-1, 256, True), "type": (0, 2, False, 1.0),
                   "vx": (-3001, 3001, 1.0), "vy": (-3001, 3001, "2"),
                   "wz": (-3141, 3141), "lift": (-1, 21), "flags": (-1, 16, 256)}
        for key, values in invalid.items():
            for value in values:
                with self.subTest(field=key, value=value), self.assertRaises(ValueError):
                    Frame(**{"seq": 0, key: value}).encode()
        with self.assertRaises(ValueError):
            Frame(0, type=4, vx=100, flags=3).encode()
        for action in ("", "go", "STOP", [], None):
            with self.subTest(action=action), self.assertRaises(ValueError):
                frame_for_action(action, 0)
