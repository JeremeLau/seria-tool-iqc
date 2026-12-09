# Serial Tool

基于 PySide6 + pyserial 的跨平台串口调试工具（Windows / macOS / Linux）。点击功能按钮，程序自动按协议组包、发送，并解析显示设备应答。

## 运行

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

串口参数固定为 8N1，波特率默认 9600（可在界面修改），硬件接口为 3.3V / GND / RX / TX。

## 使用

1. 选择串口（点“刷新”可重新扫描），点“打开串口”。
2. 点击左侧功能按钮，例如“获取电机基本信息”。
3. 右侧“解析结果”显示解析后的字段；底部“通信日志”默认只显示简要信息（功能名称、重试次数、是否应答）。勾选日志区左下角的“显示详细日志”并输入密码后，才会显示原始收发 HEX、校验失败等详细内容（仅显示开启之后产生的内容，取消勾选无需密码）。密码以 SHA-256 摘要保存在 `main.py` 的 `VERBOSE_PWD_SHA256`，只能防止随手误开，不能防止有源码的人绕过。

解析区顶部状态行格式为 `#序号  时间  结果`，序号与日志里的 `TX #序号` 一一对应，可以据此判断结果属于哪一次交互。每次发送时解析区会先清空并显示“等待应答”，发送后 200ms 内没收到应答会自动重发，最多重发 2 次（共发送 3 次），仍无应答才显示“超时无应答”（参数 `TIMEOUT_MS` / `MAX_RETRY` 在 `main.py` 顶部）；也可以点“清空解析区”手动清空。

## 协议

```
下发帧: 90 EB | L1 | V1 | F2 F1 | E1
应答帧: 90 EB | L1 | V1 | F2 F1 | 状态 | 数据... | E1
```

- `L1`：不含帧头和 L1 本身、含校验位的长度
- `V1`：协议版本，默认 0x00
- `状态`：0x00 读成功，0xFF 读失败
- `E1`：从 0x90 起到最后一个数据字节的和，取低 8 位

示例：获取电机基本信息，下发 `90 EB 04 00 03 01 83`；成功应答 `90 EB 0D 00 03 01 00 03 32 FF 01 01 01 00 64 27`。

当前支持：F2=0x03（读），F1=0x01 获取电机基本信息，返回 8 个字段（状态、位置百分比、角度、是否有总行程、芯片在线、方向、最后动作、电量）。

## 代码结构

| 文件 | 说明 |
| --- | --- |
| `protocol.py` | 组包、拆包、校验，不依赖界面 |
| `commands.py` | 命令表与字段解析规则；新增功能在 `COMMANDS` 里加一项，按钮自动生成 |
| `serial_worker.py` | 串口后台读取线程，通过 Qt 信号通知界面 |
| `main.py` | 界面入口 |
| `test_protocol.py` | 协议层测试：`python test_protocol.py` |
| `build.py` | PyInstaller 打包脚本 |

## 打包

```bash
python build.py                  # 在目标平台上执行，产物在 dist/
```

## 自动发布

推送到 `main` / `master` 分支时，GitHub Actions（`.github/workflows/release.yml`）会：

1. 取最新的 `vX.Y.Z` 标签，补丁号加 1（首次为 `v0.0.1`）；
2. 在 Windows、macOS、Linux 上分别测试并打包；
3. 创建标签并发布 Release，附上三个平台的压缩包。

首次使用前请在仓库 Settings → Actions → General → Workflow permissions 选择 Read and write。想升大版本时，手动推送 `v1.0.0` 之类的标签，后续会从它继续递增。macOS 包为 Apple Silicon 版本且未签名，首次打开需右键选择“打开”。
