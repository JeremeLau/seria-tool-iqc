from commands import COMMANDS
from protocol import FrameParser, build_frame

OK_RESP = bytes.fromhex("90 EB 0D 00 03 01 00 03 32 FF 01 01 01 00 64 27")
FAIL_RESP = bytes.fromhex("90 EB 05 00 03 01 FF 83")


def test_build_read():
    assert build_frame(0x03, 0x01) == bytes.fromhex("90 EB 04 00 03 01 83")


def test_parse_success_example():
    (f,) = FrameParser().feed(OK_RESP)
    assert f.checksum_ok and f.success and f.data.hex() == "0332ff0101010064"
    rows = dict(COMMANDS[0].parse(f))
    assert rows["电机当前状态"] == "停止"
    assert rows["电机位置百分比"] == "50%"
    assert rows["电机角度"] == "找不到"
    assert rows["电池电量"] == "100%"


def test_parse_fail_example_and_split():
    p = FrameParser()
    out = p.feed(b"\x00" + FAIL_RESP[:4]) + p.feed(FAIL_RESP[4:] + OK_RESP)
    assert len(out) == 2
    assert out[0].checksum_ok and not out[0].success and out[0].data == b""
    assert out[1].success


if __name__ == "__main__":
    test_build_read(); test_parse_success_example(); test_parse_fail_example_and_split()
    print("ok")
