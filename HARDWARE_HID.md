# 硬件 HID 鼠标模式

这个模式把鼠标按下、释放和滚轮输出改成串口指令，由单片机作为真实 USB HID 鼠标执行。

## 推荐硬件

- Arduino Leonardo / Micro / Pro Micro / RP2040 等带原生 USB HID 的板子。
- Raspberry Pi Pico：建议刷 CircuitPython。
- Arduino Uno / Nano 默认不是真 HID 鼠标，除非重刷 USB 芯片固件，不建议优先使用。

## 烧录固件

### Arduino

1. 用 Arduino IDE 打开 `firmware/arduino_hid_mouse/arduino_hid_mouse.ino`。
2. 选择支持 `Mouse.h` 的开发板，例如 Leonardo、Micro、Pro Micro。
3. 编译并上传。
4. 设备管理器里查看它对应的 COM 口。

### Raspberry Pi Pico

1. 给 Pico 刷 CircuitPython。
2. 把 `firmware/pico_circuitpython/code.py` 复制到 `CIRCUITPY` 盘根目录。
3. 把 Adafruit CircuitPython HID 库里的 `adafruit_hid` 文件夹复制到 `CIRCUITPY/lib/`。
4. 设备管理器里查看它对应的 COM 口。

## 软件里启用

建议先安装串口依赖：

```powershell
python -m pip install -r requirements.txt
```

1. 双击 `start.vbs` 启动软件。
2. 打开“硬件鼠标”页。
3. 点“刷新端口”，选择单片机的 COM 口。
4. 打开“硬件 HID 鼠标”，点“应用模式”。
5. 点“测试串口”。软件会通过单片机做一次小幅 HID 位移并移回原位，状态显示验证通过后，回到连点页面使用。

也可以用环境变量启动：

```powershell
$env:CLICKER_MOUSE_BACKEND = "hardware"
$env:CLICKER_HID_PORT = "COM6"
$env:CLICKER_HID_BAUD = "115200"
pythonw .\GlassDesktopApp.pyw
```

## 串口协议

电脑每次发送一行 ASCII 文本，以换行结尾：

```text
PING
BTN left 1
BTN left 0
CLICK left 20
WHEEL -1
MOVE 10 -5
```

按钮名支持 `left`、`right`、`middle`。`BTN` 的最后一个参数 `1` 表示按下，`0` 表示释放。`CLICK` 的最后一个参数是按住毫秒数。

## 说明

硬件模式下，鼠标移动、点击和滚轮都由单片机 HID 执行。坐标读取、截图、视觉匹配仍由电脑端完成；固定坐标点击会读取当前坐标，然后通过 HID 相对移动和反馈校准到目标点，再发送物理点击信号。

按键连发仍使用 Windows 键盘输出。如果还需要键盘也走 USB HID，需要把固件扩展为复合键盘/鼠标设备。
