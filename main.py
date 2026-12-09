"""入口：python main.py"""
import hashlib
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from commands import COMMANDS, Command
from protocol import build_frame, hexstr
from serial_worker import SerialWorker, available_ports

TIMEOUT_MS = 200   # 设备要求 200ms 内应答，否则重发
MAX_RETRY = 2      # 最多重发 2 次（共发送 1+2 次），仍无应答判定超时
# 详细日志密码的 SHA-256（源码里不放明文；仅防随手误开，不是真正的安全措施）
VERBOSE_PWD_SHA256 = "ba3beffb00376481a13273966f39a56911d9fa7b644798ac0146d58d663e3c26"


def now_str() -> str:
    """HH:MM:SS.mmm"""
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("串口调试工具")
        self.resize(900, 640)
        self.worker = SerialWorker()
        self.worker.rx_raw.connect(lambda b: self.log(f"RX {hexstr(b)}", "#198754"))
        self.worker.frame_received.connect(self.on_frame)
        self.worker.error.connect(self.on_serial_error)
        self.pending: Command | None = None
        self.seq = 0  # 发送序号，用于对应解析区与日志
        self.verbose = False  # 详细日志开关，默认关闭
        self.retry = 0
        self.timer = QTimer(self, singleShot=True, interval=TIMEOUT_MS)
        self.timer.timeout.connect(self.on_timeout)
        self._build_ui()
        self.refresh_ports()

    # ---------------- UI ----------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)

        top = QHBoxLayout()
        top.addWidget(QLabel("串口"))
        self.port_box = QComboBox()
        self.port_box.setMinimumWidth(220)
        top.addWidget(self.port_box)
        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self.refresh_ports)
        top.addWidget(btn_refresh)
        top.addWidget(QLabel("波特率"))
        self.baud_box = QComboBox()
        self.baud_box.setEditable(True)
        self.baud_box.addItems(["9600", "19200", "38400", "57600", "115200"])
        top.addWidget(self.baud_box)
        self.conn_btn = QPushButton("打开串口")
        self.conn_btn.clicked.connect(self.toggle_port)
        top.addWidget(self.conn_btn)
        self.status = QLabel("● 未连接")
        self.status.setStyleSheet("color: gray")
        top.addWidget(self.status)
        top.addStretch()
        v.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        left = QGroupBox("功能 (F2=0x03 读)")
        lv = QVBoxLayout(left)
        for cmd in COMMANDS:
            b = QPushButton(cmd.name)
            b.clicked.connect(lambda _=False, c=cmd: self.run_command(c))
            lv.addWidget(b)
        lv.addStretch()
        split.addWidget(left)

        right = QGroupBox("解析结果")
        rv = QVBoxLayout(right)
        head = QHBoxLayout()
        self.result_lbl = QLabel("")
        head.addWidget(self.result_lbl, 1)
        btn_clear = QPushButton("清空解析区")
        btn_clear.clicked.connect(self.clear_result)
        head.addWidget(btn_clear)
        rv.addLayout(head)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["项目", "值"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        rv.addWidget(self.table)
        split.addWidget(right)
        split.setStretchFactor(1, 3)
        v.addWidget(split, 3)

        logbox = QGroupBox("通信日志")
        lg = QVBoxLayout(logbox)
        self.log_view = QTextEdit(readOnly=True)
        self.log_view.setStyleSheet("font-family: Menlo, Consolas, monospace;")
        lg.addWidget(self.log_view)
        clear = QPushButton("清空")
        clear.clicked.connect(self.log_view.clear)
        foot = QHBoxLayout()
        self.verbose_chk = QCheckBox("显示详细日志（需密码）")
        self.verbose_chk.toggled.connect(self.on_verbose_toggled)
        foot.addWidget(self.verbose_chk)
        foot.addStretch()
        foot.addWidget(clear)
        lg.addLayout(foot)
        v.addWidget(logbox, 2)

    def log(self, text: str, color: str = "#000000", brief: bool = False):
        """brief=True: 简要日志，始终显示；否则为详细日志，仅在开启详细日志后显示。"""
        if not brief and not self.verbose:
            return
        self.log_view.append(
            f'<span style="color:{color}">[{now_str()}] {text}</span>')

    def on_verbose_toggled(self, checked: bool):
        """开启详细日志需输入密码；关闭无需密码。"""
        if not checked:
            self.verbose = False
            self.log("已关闭详细日志", brief=True)
            return
        pwd, ok = QInputDialog.getText(self, "详细日志", "请输入密码：", QLineEdit.Password)
        if ok and hashlib.sha256(pwd.encode()).hexdigest() == VERBOSE_PWD_SHA256:
            self.verbose = True
            self.log("已开启详细日志（仅显示开启之后的内容）", brief=True)
            return
        if ok:
            QMessageBox.warning(self, "详细日志", "密码错误")
        self.verbose_chk.blockSignals(True)
        self.verbose_chk.setChecked(False)
        self.verbose_chk.blockSignals(False)

    # ---------------- 串口 ----------------
    def refresh_ports(self):
        cur = self.port_box.currentText()
        self.port_box.clear()
        ports = available_ports()
        self.port_box.addItems(ports)
        if cur in ports:
            self.port_box.setCurrentText(cur)

    def toggle_port(self):
        if self.worker.is_open:
            self.worker.close()
            self.conn_btn.setText("打开串口")
            self.status.setText("● 未连接")
            self.status.setStyleSheet("color: gray")
            return
        try:
            self.worker.open(self.port_box.currentText(), int(self.baud_box.currentText()))
        except Exception as e:
            QMessageBox.critical(self, "打开失败", str(e))
            return
        self.conn_btn.setText("关闭串口")
        self.status.setText(f"● 已连接 {self.port_box.currentText()}")
        self.status.setStyleSheet("color: green")

    def on_serial_error(self, msg: str):
        self.log("串口错误", "#dc3545", brief=True)
        self.log(f"串口错误详情: {msg}", "#dc3545")
        if self.worker.is_open:
            self.toggle_port()

    # ---------------- 命令 ----------------
    def run_command(self, cmd: Command):
        if not self.worker.is_open:
            QMessageBox.warning(self, "提示", "请先打开串口")
            return
        self.timer.stop()
        self.pending = cmd
        self.retry = 0
        self.seq += 1
        # 每次发送先清空解析区，避免把上一次的结果误认为本次结果
        self.table.setRowCount(0)
        self.set_result(f"… [{cmd.name}] 等待应答", "#6c757d")
        self._transmit()

    def _transmit(self):
        """发送（或重发）当前待应答命令，并启动 200ms 应答计时。"""
        cmd = self.pending
        frame = build_frame(cmd.f2, cmd.f1)
        try:
            self.worker.send(frame)
        except Exception as e:
            self.log(f"#{self.seq} [{cmd.name}] 发送失败", "#dc3545", brief=True)
            self.log(f"#{self.seq} 发送失败详情: {e}", "#dc3545")
            self.set_result(f"[{cmd.name}] 发送失败: {e}", "#dc3545")
            self.pending = None
            return
        if self.retry == 0:
            self.log(f"#{self.seq} [{cmd.name}] 发送", brief=True)
        else:
            self.log(f"#{self.seq} [{cmd.name}] 重试 {self.retry}/{MAX_RETRY}", "#fd7e14", brief=True)
        tag = "" if self.retry == 0 else f" (重发 {self.retry}/{MAX_RETRY})"
        self.log(f"TX #{self.seq}{tag} [{cmd.name}] {hexstr(frame)}", "#0a58ca")
        self.timer.start()

    def set_result(self, text: str, color: str):
        """顶部状态行带序号和时间，可与日志中的 TX #n 对应。"""
        self.result_lbl.setText(f"#{self.seq}  {now_str()}  {text}")
        self.result_lbl.setStyleSheet(f"color: {color}")

    def clear_result(self):
        self.table.setRowCount(0)
        self.result_lbl.setText("")
        self.pending = None
        self.timer.stop()

    def on_timeout(self):
        if not self.pending:
            return
        if self.retry < MAX_RETRY:
            self.retry += 1
            self.set_result(f"… [{self.pending.name}] 重发中 ({self.retry}/{MAX_RETRY})", "#fd7e14")
            self._transmit()
            return
        self.log(f"#{self.seq} [{self.pending.name}] 无应答（已重试 {MAX_RETRY} 次）", "#dc3545", brief=True)
        self.log(f"#{self.seq} [{self.pending.name}] 重发 {MAX_RETRY} 次后仍无应答，判定超时", "#dc3545")
        self.set_result(f"[{self.pending.name}] 超时无应答（已重发 {MAX_RETRY} 次）", "#dc3545")
        self.pending = None

    def on_frame(self, f):
        if not f.checksum_ok:
            self.log("收到帧校验失败，已忽略", "#dc3545")
            return
        cmd = next((c for c in COMMANDS if (c.f2, c.f1) == (f.f2, f.f1)), None)
        if cmd is None:
            self.log(f"未知应答 F2={f.f2:02X} F1={f.f1:02X}", "#dc3545")
            return
        if self.pending is cmd:
            self.pending = None
            self.timer.stop()
            self.log(f"#{self.seq} [{cmd.name}] 已应答", "#198754", brief=True)
        self.table.setRowCount(0)
        if not f.success:
            self.set_result(f"✗ [{cmd.name}] 读操作失败 (状态 0x{f.status:02X})", "#dc3545")
            return
        self.set_result(f"✓ [{cmd.name}] 读操作成功", "#198754")
        for k, val in cmd.parse(f):
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(k))
            self.table.setItem(r, 1, QTableWidgetItem(val))

    def closeEvent(self, e):
        if self.worker.is_open:
            self.worker.close()
        super().closeEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
