"""打包脚本: python build.py [版本号]
需在目标平台上运行（Windows 出 .exe，macOS 出 .app，Linux 出可执行文件），产物在 dist/。
"""
import sys

import PyInstaller.__main__

NAME = "SerialTool"

args = [
    "main.py",
    "--name", NAME,
    "--windowed",      # 不弹控制台
    "--noconfirm",
    "--clean",
    # "--icon", "assets/icon.ico",   # Windows 用 .ico，macOS 用 .icns
]
# Windows/Linux 单文件；macOS 的 .app 用目录模式更稳
if sys.platform != "darwin":
    args.append("--onefile")

if __name__ == "__main__":
    PyInstaller.__main__.run(args)
