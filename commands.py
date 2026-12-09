"""命令表：新增功能只需在 COMMANDS 里加一项，界面按钮自动生成。"""
from dataclasses import dataclass
from typing import Callable

from protocol import Frame

F2_READ = 0x03


def _map(d: dict):
    return lambda v: d.get(v, f"未知(0x{v:02X})")


def _ff(unit: str):
    return lambda v: "找不到" if v == 0xFF else f"{v}{unit}"


# 4.3 电机基本信息表 (F2=0x03, F1=0x01)，顺序即数据1~数据8
BASIC_INFO_FIELDS: list[tuple[str, Callable[[int], str]]] = [
    ("电机当前状态", _map({0x01: "打开", 0x02: "关闭", 0x03: "停止"})),
    ("电机位置百分比", _ff("%")),
    ("电机角度", _ff("°")),
    ("是否具有总行程", _map({0x00: "无总行程", 0x01: "有总行程"})),
    ("电机芯片是否在线", _map({0x00: "智能芯片离线", 0x01: "智能芯片在线"})),
    ("电机方向", _map({0x01: "正方向", 0x02: "反方向"})),
    ("最后一次成功执行的动作", lambda v: f"0x{v:02X}"),
    ("电池电量", lambda v: f"{v}%"),
]


def parse_basic_info(frame: Frame) -> list[tuple[str, str]]:
    rows = []
    for i, (name, fn) in enumerate(BASIC_INFO_FIELDS):
        rows.append((name, fn(frame.data[i]) if i < len(frame.data) else "(无数据)"))
    return rows


@dataclass
class Command:
    name: str
    f2: int
    f1: int
    parse: Callable[[Frame], list[tuple[str, str]]]


COMMANDS: list[Command] = [
    Command("获取电机基本信息", F2_READ, 0x01, parse_basic_info),
]
