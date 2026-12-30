"""PineCAM-AGV v1 DRAFT（项目草案）下行编码。上行使用 PineCAM-AGV ACK v1 DRAFT。"""
import struct
from dataclasses import dataclass

PROTOCOL = "PineCAM-AGV v1 DRAFT（项目草案）"
VERSION = 0x01


def crc16_ccitt_false(data: bytes) -> int:
    """poly=0x1021, init=0xFFFF, refin=refout=false, xorout=0."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ (0x1021 if crc & 0x8000 else 0)) & 0xFFFF
    return crc


def _check(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("%s 必须是 %d..%d 之间的整数" % (name, low, high))


def next_seq(seq: int) -> int:
    _check("seq", seq, 0, 255)
    return (seq + 1) & 0xFF


@dataclass(frozen=True)
class Frame:
    seq: int
    type: int = 0x01
    vx: int = 0  # mm/s
    vy: int = 0  # mm/s
    wz: int = 0  # mrad/s，逆时针为正
    lift: int = 0  # cm
    flags: int = 0x06

    def encode(self):
        """Return (wire bytes, uppercase hex); CRC covers only offsets 2..13."""
        _check("seq", self.seq, 0, 255)
        if type(self.type) is not int or self.type not in (0x01, 0x04):
            raise ValueError("仅支持速度模式和急停")
        _check("linear.x", self.vx, -3000, 3000)
        _check("linear.y", self.vy, -3000, 3000)
        _check("angular.z", self.wz, -3140, 3140)
        _check("lift", self.lift, 0, 20)
        _check("flags", self.flags, 0, 0x0F)
        if self.type == 0x04 and (self.vx, self.vy, self.wz, self.lift, self.flags) != (0, 0, 0, 0, 3):
            raise ValueError("急停要求速度和升降为零，flags=0x03")
        payload = struct.pack("<BBBhhhBBB", VERSION, self.seq, self.type, self.vx,
                              self.vy, self.wz, self.lift, self.flags, 0)
        wire = b"\xA5\x5A" + payload + struct.pack("<H", crc16_ccitt_false(payload)) + b"\x5A"
        return wire, wire.hex().upper()


_ACTIONS = {
    "forward": {"vx": 150},
    "backward": {"vx": -150},
    "left": {"wz": 500},
    "right": {"wz": -500},
    "stop": {},
    "estop": {"type": 0x04, "flags": 0x03},
}


def frame_for_action(action: str, seq: int) -> Frame:
    if not isinstance(action, str) or action not in _ACTIONS:
        raise ValueError("action 仅支持 " + "/".join(_ACTIONS))
    return Frame(seq, **_ACTIONS[action])

ACK_PROTOCOL = "PineCAM-AGV ACK v1 DRAFT"


def parse_ack(raw, seq, previous, action):
    if len(raw) != 12:
        raise ValueError("no ACK" if not raw else "ACK length")
    if raw[:2] != bytes.fromhex("5AA5") or raw[-1] != 0xA5:
        raise ValueError("ACK framing")
    version, echo, status, count, crc = struct.unpack("<BBBIH", raw[2:11])
    if crc != crc16_ccitt_false(raw[2:9]):
        raise ValueError("ACK CRC")
    if version != VERSION or status not in range(4):
        raise ValueError("ACK version/status")
    if echo != seq:
        raise ValueError("ACK seq")
    if status in (1, 2):
        raise ValueError("ACK invalid command status=%02X" % status)
    if (status == 0) != (action == "stop"):
        raise ValueError("ACK action/status mismatch")
    if count <= previous:
        raise ValueError("ACK stale count")
    return dict(acceptance=status == 0, version=version, status=status, seq=echo,
                rx_ok_count=count, raw_hex=raw.hex().upper())
