"""串口封装：后台线程读取，通过 Qt 信号（自动跨线程排队）通知界面。"""
import threading

import serial
from PySide6.QtCore import QObject, Signal
from serial.tools import list_ports

from protocol import Frame, FrameParser


def available_ports() -> list[str]:
    return [p.device for p in list_ports.comports()]


class SerialWorker(QObject):
    rx_raw = Signal(bytes)
    frame_received = Signal(object)  # Frame
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self._ser: serial.Serial | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._parser = FrameParser()

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self, port: str, baudrate: int = 9600):
        self._ser = serial.Serial(
            port=port, baudrate=baudrate, bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE, timeout=0.05,
        )
        self._parser.reset()
        self._stop.clear()
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        if self._ser:
            self._ser.close()
        self._ser = None

    def send(self, data: bytes):
        if not self.is_open:
            raise RuntimeError("串口未打开")
        self._ser.write(data)

    def _read_loop(self):
        while not self._stop.is_set():
            try:
                chunk = self._ser.read(256)
            except Exception as e:  # 设备被拔出等
                self.error.emit(str(e))
                return
            if not chunk:
                continue
            self.rx_raw.emit(chunk)
            for f in self._parser.feed(chunk):
                self.frame_received.emit(f)
