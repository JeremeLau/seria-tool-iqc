"""协议层：组包 / 拆包 / 校验（与串口、界面解耦）。

下发帧: 90 EB | L1 | V1 | F2 F1 | E1
应答帧: 90 EB | L1 | V1 | F2 F1 | 状态(00 成功 / FF 失败) | 数据... | E1
L1 = 不含帧头和 L1 本身、含校验位的长度
E1 = 从帧头 0x90 起到最后一个数据字节的和，取低 8 位
"""
from dataclasses import dataclass

HEADER = bytes([0x90, 0xEB])
STATUS_OK = 0x00
STATUS_FAIL = 0xFF


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def build_frame(f2: int, f1: int, version: int = 0x00) -> bytes:
    payload = bytes([version, f2, f1])
    frame = HEADER + bytes([len(payload) + 1]) + payload
    return frame + bytes([checksum(frame)])


@dataclass
class Frame:
    raw: bytes
    version: int
    f2: int
    f1: int
    status: int
    data: bytes
    checksum_ok: bool

    @property
    def success(self) -> bool:
        return self.status == STATUS_OK


class FrameParser:
    """流式解析：feed() 喂入任意分片的串口字节，返回完整帧列表。"""

    MIN_L1 = 5  # V1 F2 F1 状态 E1

    def __init__(self):
        self._buf = bytearray()

    def reset(self):
        self._buf.clear()

    def feed(self, chunk: bytes) -> list[Frame]:
        self._buf.extend(chunk)
        frames: list[Frame] = []
        while True:
            idx = self._buf.find(HEADER)
            if idx < 0:
                del self._buf[:-1]  # 留一个字节，防帧头被拆开
                break
            if idx > 0:
                del self._buf[:idx]
            if len(self._buf) < 3:
                break
            l1 = self._buf[2]
            if l1 < self.MIN_L1:
                del self._buf[:2]
                continue
            total = 3 + l1
            if len(self._buf) < total:
                break
            raw = bytes(self._buf[:total])
            del self._buf[:total]
            frames.append(Frame(
                raw=raw, version=raw[3], f2=raw[4], f1=raw[5], status=raw[6],
                data=raw[7:-1], checksum_ok=checksum(raw[:-1]) == raw[-1],
            ))
        return frames


def hexstr(b: bytes) -> str:
    return " ".join(f"{x:02X}" for x in b)
