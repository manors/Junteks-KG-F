<p align="center">
  <a href="#english">English</a> | <a href="#简体中文">简体中文</a>
</p>

---

<a id="english"></a>

# Junteks KG-F BLE Protocol Specification

This document describes the Bluetooth Low Energy (BLE) GATT characteristics, Binary BCD protocol, and ASCII RS485 fallback protocol implemented in [`protocol.py`](custom_components/junteks_kg_f/protocol.py) and [`const.py`](custom_components/junteks_kg_f/const.py).

## 1. BLE GATT Profile

| Item | Value | Notes |
| :--- | :--- | :--- |
| Advertised Local Name | `BTG*` | e.g. `BTG023` |
| GATT Service UUID | `0000fff0-0000-1000-8000-00805f9b34fb` | `0xFFF0` |
| Notify Characteristic UUID | `0000fff1-0000-1000-8000-00805f9b34fb` | `0xFFF1` (RX from meter) |
| Write Characteristic UUID | `0000fff2-0000-1000-8000-00805f9b34fb` | `0xFFF2` (TX to meter, `write-without-response`) |

### Connection Handshake

After enabling notifications on `0xFFF1`, send the binary handshake frame to `0xFFF2`:

```text
BB 9A A9 10 EE
```

- Newer firmware responds with **Binary BCD** telemetry/settings frames ending in `0xEE`.
- Older firmware (or RS485 passthrough adapters) ignores binary frames and responds to **ASCII** commands (`:R00=...`, `:R50=...`, `:R51=...`) ending in `\r\n`.

---

## 2. Binary BCD Protocol (`0xEE` Terminated)

### 2.1 Frame Structure

```text
[Header (1 byte)] [Data + Tag stream ...] [Checksum (1 byte)] [0xEE]
```

- **Terminator**: `0xEE`
- **Header (`frame[0]`)**:
  - Normal telemetry / settings frame: parsed byte-by-byte from `frame[1:-2]`.
  - `0xAA`: Offline history curve frame (`binary_curve`), skipped by real-time telemetry parser.
- **Checksum (`frame[-2]`)**:
  ```python
  checksum = dec_to_bcd_byte(sum(frame[:-2]) % 100)
  ```
  *(Note: `0x0C` (decimal 12) is also accepted as a valid checksum.)*

### 2.2 BCD Stream Encoding

Each parameter in `frame[1:-2]` is encoded as **0 or more big-endian BCD value bytes (`< 0xA0`)** followed by a **1-byte Tag (`>= 0xA0`)**:

- Value byte (`b < 0xA0`): `val = val * 100 + ((b >> 4) * 10 + (b & 0x0F))`
- Tag byte (`b >= 0xA0`): applies `val` to tag `b`, then resets `val = 0`.

Example: `[0x12, 0x34, 0xC0]` -> `val = 12 * 100 + 34 = 1234` -> Tag `0xC0` (Voltage) = `1234 / 100.0 = 12.34 V`.

### 2.3 Binary Tag Reference

| Dec | Hex | Field / Entity | Scale / Formula | Unit | Access |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `163` | `0xA3` | Clear Accumulated Data | Write `0` | - | W |
| `164` | `0xA4` | Zero Current | Write `99` | - | W |
| `165` | `0xA5` | Factory Reset | Write `0` | - | W |
| `166` | `0xA6` | Restart Meter | Write `0` | - | W |
| `176` | `0xB0` | Preset Capacity (`preset_capacity`) | `val / 10.0` (Write `round(v * 10)`) | `Ah` | R/W |
| `177` | `0xB1` | Over-Temperature Protection (`otp`) | `val - 100` (`< -20` = `None`; Write `v + 100`) | `°C` | R/W |
| `178` | `0xB2` | Voltage Calibration (`voltage_cal`) | `val - 100` (`100` = `0`; Write `v + 100`) | - | R/W |
| `179` | `0xB3` | Current Calibration (`current_cal`) | `val - 100` (`100` = `0`; Write `v + 100`) | - | R/W |
| `180` | `0xB4` | Temperature Calibration (`temperature_cal`) | `val - 100` (`100` = `0`; Write `v + 100`) | `°C` | R/W |
| `182` | `0xB6` | Current Ratio (`current_ratio`) | `1 if val == 0 else val` | - | R/W |
| `183` | `0xB7` | Relay Mode (`relay_mode`) | `0` = `normally_open`, `1` = `normally_closed` | - | R/W |
| `192` | `0xC0` | Voltage (`voltage`) | `val / 100.0` | `V` | R |
| `193` | `0xC1` | Current Magnitude (`current_abs`) | `val / 100.0` (sign from Tag `0xD1`) | `A` | R |
| `194` | `0xC2` | Protection Delay Time (`delay_time`) | `val` | `s` | R/W |
| `195` | `0xC3` | Protection Revert Time (`protect_revert_time`) | `val` | `s` | R/W |
| `196` | `0xC4` | Device Address (`device_address`) | `val` (`1–99`) | - | R/W |
| `197` | `0xC5` | Over-Voltage Protection (`ovp`) | `val / 100.0` (Write `round(v * 100)`) | `V` | R/W |
| `198` | `0xC6` | Low-Voltage Protection (`lvp`) | `val / 100.0` (Write `round(v * 100)`) | `V` | R/W |
| `199` | `0xC7` | Discharge Over-Current (`ocp`) | `val / 100.0` (Write `round(v * 100)`) | `A` | R/W |
| `200` | `0xC8` | Charge Over-Current (`ncp`) | `val / 100.0` (Write `round(v * 100)`) | `A` | R/W |
| `201` | `0xC9` | Over-Power Protection (`opp`) | `val / 100.0` (Write `round(v * 100)`) | `W` | R/W |
| `208` | `0xD0` | Output / Protection State (`output`) | See Section 4 (`0`=ON, `99`=OFF) | - | R/W |
| `209` | `0xD1` | Current Direction (`current_direction`) | `0` = `discharging`, `1` = `charging` | - | R |
| `210` | `0xD2` | Remaining Capacity (`remaining_capacity`) | `val / 1000.0` | `Ah` | R |
| `211` | `0xD3` | Cumulative Capacity (`cumulative_capacity`) | `val / 1000.0` | `Ah` | R |
| `212` | `0xD4` | Cumulative Energy (`energy`) | `val / 100000.0` | `kWh` | R |
| `213` | `0xD5` | Runtime (`runtime`) | `val` | `s` | R |
| `214` | `0xD6` | Remaining Time (`remaining_time`) | `val` | `min` | R |
| `215` | `0xD7` | Internal Resistance (`internal_resistance`) | `val / 100.0` | `mΩ` | R |
| `216` | `0xD8` | Power Magnitude (`power_abs`) | `val / 100.0` (sign from Tag `0xD1`) | `W` | R |
| `217` | `0xD9` | External Temperature (`temperature`) | `val - 100` (`< -20` = `None`) | `°C` | R |
| `224` | `0xE0` | Model (`model`) | `KG{val % 1000}{"H" if val // 1000 == 1 else "F"}` | - | R |
| `225` | `0xE1` | Serial Number (`serial_number`) | `val` (`8629` = IAP mode, ignored) | - | R |
| `226` | `0xE2` | Firmware Version (`firmware_version`) | `val / 100.0` | - | R |
| `227` | `0xE3` | Low-Temp Protection (`ltp`) | `val - 100` (`79` = `-21` = disabled; `< -21` = `None`) | `°C` | R/W |
| `228` | `0xE4` | Discharge Capacity Ratio (`discharge_capacity_ratio`) | `val / 100.0` (Write `round(v * 100)`) | - | R/W |
| `229` | `0xE5` | Modbus-RTU Mode (`rtu_mode`) | `0` = `OFF`, non-zero (`1`) = `ON` | - | R/W |
| `230` | `0xE6` | Full Charge Voltage (`full_voltage`) | `val / 100.0` (Write `round(v * 100)`) | `V` | R/W |
| `231` | `0xE7` | Empty Battery Voltage (`low_voltage`) | `val / 100.0` (Write `round(v * 100)`) | `V` | R/W |
| `232` | `0xE8` | Full Charge Current Ratio (`full_current`) | `val / 10.0` (Write `round(v * 10)`) | `%` | R/W |
| `233` | `0xE9` | Full/Empty Detect Time (`detect_time`) | `val / 10.0` (Write `round(v * 10)`) | `min` | R/W |
| `240` | `0xF0` | Serial Baud Rate (`baud_rate`) | `val * 100` | `bps` | R |

### 2.4 Binary Write Frame Format

```python
body = bytes([0xBB]) + int_to_bcd_bytes(value) + bytes([tag])
chk = dec_to_bcd_byte(sum(body) % 100)
frame = body + bytes([chk, 0xEE])
```

Common control commands:
- Output ON: `build_binary_command(0, 208)`
- Output OFF: `build_binary_command(99, 208)`
- Zero Current: `build_binary_command(99, 164)`
- Clear Accumulated Data: `build_binary_command(0, 163)`
- Factory Reset: `build_binary_command(0, 165)`
- Restart Meter: `build_binary_command(0, 166)`
- Relay Normally Open / Closed: `build_binary_command(0, 183)` / `build_binary_command(1, 183)`
- RTU Mode OFF / ON: `build_binary_command(0, 229)` / `build_binary_command(1, 229)`

---

## 3. ASCII RS485 Passthrough Protocol (`\r\n` Terminated)

### 3.1 Frame Format & Checksum

```text
:<CMD>=<address>,<checksum>,<val_0>,<val_1>,...,\r\n
```

- **Checksum**: `calc_chk = (sum(vals) % 255) + 1` (responses with `recv_chk == 0` are also accepted).

### 3.2 Read Commands

| Command | Purpose |
| :--- | :--- |
| `:R00=1,2,1,\r\n` | Read device info (model, firmware, serial number) |
| `:R50=1,2,1,\r\n` | Read real-time measurements |
| `:R51=1,2,1,\r\n` | Read protection & configuration settings |

### 3.3 ASCII Response Field Mapping

- **`:r00`** (`vals[0..2]`): `model_code` (`KG{c%1000}{H|F}`), `firmware_version / 100.0`, `serial_number`.
- **`:r50`** (`vals[0..11]`):
  - `[0]` Voltage (`vals[0] / 100.0` V)
  - `[1]` Current magnitude (`vals[1] / 100.0` A)
  - `[2]` Remaining capacity (`vals[2] / 1000.0` Ah)
  - `[3]` Cumulative capacity (`vals[3] / 1000.0` Ah)
  - `[4]` Cumulative energy (`vals[4] / 100000.0` kWh)
  - `[5]` Runtime (`vals[5]` s)
  - `[6]` Temperature (`vals[6] - 100` °C, `< -20` = `None`)
  - `[7]` Reserved
  - `[8]` Output state code
  - `[9]` Direction code (`0` = discharging, `1` = charging)
  - `[10]` Remaining time (`vals[10]` min)
  - `[11]` Internal resistance (`vals[11] / 100.0` mΩ)
  - Power is derived as `round(voltage_v * current_abs_a, 2)`.
- **`:r51`** (`vals[0..14]`): `ovp / 100`, `lvp / 100`, `ocp / 100`, `ncp / 100`, `opp / 100`, `otp - 100`, `protect_revert_time`, `delay_time`, `preset_capacity / 10`, `voltage_cal - 100`, `current_cal - 100`, `temperature_cal - 100`, `[12]` reserved, `[13]` `relay_mode` (`1`=NC, else NO), `[14]` `current_ratio`.

### 3.4 ASCII Write Commands

| Action | Frame |
| :--- | :--- |
| Output ON | `:W10=1,2,1,\r\n` |
| Output OFF | `:W10=1,0,0,\r\n` |
| Relay Normally Open | `:W34=1,0,0,\r\n` |
| Relay Normally Closed | `:W34=1,2,1,\r\n` |
| Factory Reset | `:W35=1,2,1,\r\n` |
| Zero Current | `:W61=1,2,1,\r\n` |
| Clear Accumulated Data | `:W62=1,2,1,\r\n` |

---

## 4. State Enumerations & Derived Values

- **Output / Protection State (`OUTPUT_STATES`)**:
  - `0`: `ON`
  - `1`: `OVP` (Over-Voltage Protection)
  - `2`: `OCP` (Discharge Over-Current Protection)
  - `3`: `LVP` (Low-Voltage Protection)
  - `4`: `NCP` (Charge Over-Current Protection)
  - `5`: `OPP` (Over-Power Protection)
  - `6`: `OTP` (Over-Temperature Protection)
  - `99`: `OFF`
- **Signed Current, Power & SOC (`update_derived`)**:
  - If `current_abs_a == 0`: `current_a = 0.0`, `power_w = 0.0`, `direction = "idle"`.
  - If `direction_code == 1` (`charging`): `current_a = +current_abs_a`, `power_w = +power_abs_w`.
  - If `direction_code == 0` (`discharging`): `current_a = -current_abs_a`, `power_w = -power_abs_w`.
  - `soc_percent = round(clamp((remaining_capacity_ah / preset_capacity_ah) * 100.0, 0.0, 100.0), 1)`.

---

<a id="简体中文"></a>

# Junteks KG-F 蓝牙协议解析文档

本文档基于项目源码 [`protocol.py`](custom_components/junteks_kg_f/protocol.py) 与 [`const.py`](custom_components/junteks_kg_f/const.py)，整理 Junteks KG-F 系列库仑计的 BLE GATT 特征值、二进制 BCD 协议与 ASCII RS485 兼容协议格式。

## 1. BLE GATT 特征值

| 项目 | UUID / 值 | 说明 |
| :--- | :--- | :--- |
| 蓝牙广播名称 | `BTG*` | 例如 `BTG023` |
| 服务 UUID (Service) | `0000fff0-0000-1000-8000-00805f9b34fb` | `0xFFF0` |
| 通知特征 UUID (Notify) | `0000fff1-0000-1000-8000-00805f9b34fb` | `0xFFF1`（接收库仑计推送数据） |
| 写入特征 UUID (Write) | `0000fff2-0000-1000-8000-00805f9b34fb` | `0xFFF2`（向库仑计下发指令，`write-without-response`） |

### 建连握手

订阅 `0xFFF1` 通知后，向 `0xFFF2` 发送二进制握手帧：

```text
BB 9A A9 10 EE
```

- 新版固件会返回以 `0xEE` 结尾的 **二进制 BCD 协议** 帧。
- 老版固件（或 RS485 透传模块）会忽略二进制帧，需发送以 `\r\n` 结尾的 **ASCII 协议** 查询指令（`:R00=...`、`:R50=...`、`:R51=...`）。

---

## 2. 二进制 BCD 协议（以 `0xEE` 结尾）

### 2.1 帧结构

```text
[帧头 (1 byte)] [数值 BCD 字节 + Tag (>=0xA0) ...] [校验和 (1 byte)] [0xEE]
```

- **帧尾结束符**：`0xEE`
- **帧头（`frame[0]`）**：
  - 常规遥测/参数帧：解析 `frame[1:-2]` 载荷。
  - `0xAA`：离线历史曲线数据帧（`binary_curve`），实时解析器直接跳过。
- **校验和（`frame[-2]`）**：
  ```python
  checksum = dec_to_bcd_byte(sum(frame[:-2]) % 100)
  ```
  *（注：依据逆向源码 `MainActivity.java`，校验值 `0x0C`（十进制 12）同样视为有效。）*

### 2.2 BCD 数据流编码规则

`frame[1:-2]` 由若干组 **“0 个或多个大端 BCD 数值字节（`< 0xA0`）+ 1 个 Tag 字节（`>= 0xA0`）”** 组成：

- 数值字节（`b < 0xA0`）：`val = val * 100 + ((b >> 4) * 10 + (b & 0x0F))`
- 标签字节（`b >= 0xA0`）：将当前累计的 `val` 赋给该 Tag，随后 `val` 归零。

示例：`[0x12, 0x34, 0xC0]` -> `val = 12 * 100 + 34 = 1234` -> Tag `0xC0`（电压）= `1234 / 100.0 = 12.34 V`。

### 2.3 二进制 Tag 对照表

| 十进制 | 十六进制 | 参数 / 实体 | 换算 / 编码公式 | 单位 | 读写 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `163` | `0xA3` | 累计数据清零 | 写入 `0` | - | W |
| `164` | `0xA4` | 电流归零 | 写入 `99` | - | W |
| `165` | `0xA5` | 恢复出厂设置 | 写入 `0` | - | W |
| `166` | `0xA6` | 重启库仑计 | 写入 `0` | - | W |
| `176` | `0xB0` | 预设容量 (`preset_capacity`) | `val / 10.0`（写入 `round(v * 10)`） | `Ah` | R/W |
| `177` | `0xB1` | 过温保护 (`otp`) | `val - 100`（`< -20` 为 `None`；写入 `v + 100`） | `°C` | R/W |
| `178` | `0xB2` | 电压校准微调 (`voltage_cal`) | `val - 100`（`100` 表示 `0`；写入 `v + 100`） | - | R/W |
| `179` | `0xB3` | 电流校准微调 (`current_cal`) | `val - 100`（`100` 表示 `0`；写入 `v + 100`） | - | R/W |
| `180` | `0xB4` | 温度校准微调 (`temperature_cal`) | `val - 100`（`100` 表示 `0`；写入 `v + 100`） | `°C` | R/W |
| `182` | `0xB6` | 电流倍数 (`current_ratio`) | `1 if val == 0 else val` | - | R/W |
| `183` | `0xB7` | 继电器类型 (`relay_mode`) | `0` = 常开 (`normally_open`)，`1` = 常闭 (`normally_closed`) | - | R/W |
| `192` | `0xC0` | 电压 (`voltage`) | `val / 100.0` | `V` | R |
| `193` | `0xC1` | 电流绝对值 (`current_abs`) | `val / 100.0`（正负号由 Tag `0xD1` 决定） | `A` | R |
| `194` | `0xC2` | 保护延迟时间 (`delay_time`) | `val` | `s` | R/W |
| `195` | `0xC3` | 保护恢复时间 (`protect_revert_time`) | `val` | `s` | R/W |
| `196` | `0xC4` | 设备通讯地址 (`device_address`) | `val`（`1–99`） | - | R/W |
| `197` | `0xC5` | 过压保护 (`ovp`) | `val / 100.0`（写入 `round(v * 100)`） | `V` | R/W |
| `198` | `0xC6` | 欠压保护 (`lvp`) | `val / 100.0`（写入 `round(v * 100)`） | `V` | R/W |
| `199` | `0xC7` | 放电过流保护 (`ocp`) | `val / 100.0`（写入 `round(v * 100)`） | `A` | R/W |
| `200` | `0xC8` | 充电过流保护 (`ncp`) | `val / 100.0`（写入 `round(v * 100)`） | `A` | R/W |
| `201` | `0xC9` | 过功率保护 (`opp`) | `val / 100.0`（写入 `round(v * 100)`） | `W` | R/W |
| `208` | `0xD0` | 输出/保护状态 (`output`) | 见第 4 节（`0`=开启，`99`=关闭） | - | R/W |
| `209` | `0xD1` | 电流方向 (`current_direction`) | `0` = 放电 (`discharging`)，`1` = 充电 (`charging`) | - | R |
| `210` | `0xD2` | 剩余容量 (`remaining_capacity`) | `val / 1000.0` | `Ah` | R |
| `211` | `0xD3` | 累计容量 (`cumulative_capacity`) | `val / 1000.0` | `Ah` | R |
| `212` | `0xD4` | 累计电能 (`energy`) | `val / 100000.0` | `kWh` | R |
| `213` | `0xD5` | 运行时间 (`runtime`) | `val` | `s` | R |
| `214` | `0xD6` | 续航时间 (`remaining_time`) | `val` | `min` | R |
| `215` | `0xD7` | 电池内阻 (`internal_resistance`) | `val / 100.0` | `mΩ` | R |
| `216` | `0xD8` | 功率绝对值 (`power_abs`) | `val / 100.0`（正负号由 Tag `0xD1` 决定） | `W` | R |
| `217` | `0xD9` | 外部温度 (`temperature`) | `val - 100`（`< -20` 为 `None`） | `°C` | R |
| `224` | `0xE0` | 设备型号 (`model`) | `KG{val % 1000}{"H" if val // 1000 == 1 else "F"}` | - | R |
| `225` | `0xE1` | 设备序列号 (`serial_number`) | `val`（`8629` 表示 IAP 模式，忽略） | - | R |
| `226` | `0xE2` | 固件版本 (`firmware_version`) | `val / 100.0` | - | R |
| `227` | `0xE3` | 低温保护 (`ltp`) | `val - 100`（`79` 即 `-21` 表示关闭；`< -21` 为 `None`） | `°C` | R/W |
| `228` | `0xE4` | 放电容量倍数 (`discharge_capacity_ratio`) | `val / 100.0`（写入 `round(v * 100)`） | - | R/W |
| `229` | `0xE5` | Modbus-RTU 模式 (`rtu_mode`) | `0` = `OFF`，非 0（`1`）= `ON` | - | R/W |
| `230` | `0xE6` | 满电电压 (`full_voltage`) | `val / 100.0`（写入 `round(v * 100)`） | `V` | R/W |
| `231` | `0xE7` | 亏电电压 (`low_voltage`) | `val / 100.0`（写入 `round(v * 100)`） | `V` | R/W |
| `232` | `0xE8` | 满电电流比例 (`full_current`) | `val / 10.0`（写入 `round(v * 10)`） | `%` | R/W |
| `233` | `0xE9` | 满电/亏电检测时间 (`detect_time`) | `val / 10.0`（写入 `round(v * 10)`） | `min` | R/W |
| `240` | `0xF0` | 串口波特率 (`baud_rate`) | `val * 100` | `bps` | R |

### 2.4 二进制写入帧构造方法

```python
body = bytes([0xBB]) + int_to_bcd_bytes(value) + bytes([tag])
chk = dec_to_bcd_byte(sum(body) % 100)
frame = body + bytes([chk, 0xEE])
```

常用控制指令：
- 输出开启 / 关闭：`build_binary_command(0, 208)` / `build_binary_command(99, 208)`
- 电流归零：`build_binary_command(99, 164)`
- 累计数据清零：`build_binary_command(0, 163)`
- 恢复出厂设置：`build_binary_command(0, 165)`
- 重启库仑计：`build_binary_command(0, 166)`
- 继电器常开 / 常闭：`build_binary_command(0, 183)` / `build_binary_command(1, 183)`
- RTU 模式关闭 / 开启：`build_binary_command(0, 229)` / `build_binary_command(1, 229)`

---

## 3. ASCII RS485 透传协议（以 `\r\n` 结尾）

### 3.1 帧格式与校验

```text
:<CMD>=<address>,<checksum>,<val_0>,<val_1>,...,\r\n
```

- **校验和**：`calc_chk = (sum(vals) % 255) + 1`（返回帧中 `recv_chk == 0` 时同样放行）。

### 3.2 查询指令

| 指令 | 作用 |
| :--- | :--- |
| `:R00=1,2,1,\r\n` | 读取设备信息（型号、固件版本、序列号） |
| `:R50=1,2,1,\r\n` | 读取实时测量数据 |
| `:R51=1,2,1,\r\n` | 读取保护与配置参数 |

### 3.3 响应字段索引

- **`:r00`**（`vals[0..2]`）：型号编码（`KG{c%1000}{H|F}`）、`firmware_version / 100.0`、`serial_number`。
- **`:r50`**（`vals[0..11]`）：
  - `[0]` 电压（`vals[0] / 100.0` V）
  - `[1]` 电流绝对值（`vals[1] / 100.0` A）
  - `[2]` 剩余容量（`vals[2] / 1000.0` Ah）
  - `[3]` 累计容量（`vals[3] / 1000.0` Ah）
  - `[4]` 累计电能（`vals[4] / 100000.0` kWh）
  - `[5]` 运行时间（`vals[5]` s）
  - `[6]` 外部温度（`vals[6] - 100` °C，`< -20` 为 `None`）
  - `[7]` 保留字段
  - `[8]` 输出/保护状态码
  - `[9]` 电流方向码（`0` = 放电，`1` = 充电）
  - `[10]` 续航时间（`vals[10]` min）
  - `[11]` 电池内阻（`vals[11] / 100.0` mΩ）
  - 功率通过 `round(voltage_v * current_abs_a, 2)` 计算。
- **`:r51`**（`vals[0..14]`）：依次为 `ovp / 100`、`lvp / 100`、`ocp / 100`、`ncp / 100`、`opp / 100`、`otp - 100`、`protect_revert_time`、`delay_time`、`preset_capacity / 10`、`voltage_cal - 100`、`current_cal - 100`、`temperature_cal - 100`、`[12]` 保留、`[13]` `relay_mode`（`1`=常闭，其余常开）、`[14]` `current_ratio`。

### 3.4 ASCII 写入指令

| 操作 | 指令帧 |
| :--- | :--- |
| 输出开启 | `:W10=1,2,1,\r\n` |
| 输出关闭 | `:W10=1,0,0,\r\n` |
| 继电器常开 | `:W34=1,0,0,\r\n` |
| 继电器常闭 | `:W34=1,2,1,\r\n` |
| 恢复出厂设置 | `:W35=1,2,1,\r\n` |
| 电流归零 | `:W61=1,2,1,\r\n` |
| 累计数据清零 | `:W62=1,2,1,\r\n` |

---

## 4. 状态枚举与派生逻辑

- **输出 / 保护状态（`OUTPUT_STATES`）**：
  - `0`：`ON`（正常输出）
  - `1`：`OVP`（过压保护）
  - `2`：`OCP`（放电过流保护）
  - `3`：`LVP`（欠压保护）
  - `4`：`NCP`（充电过流保护）
  - `5`：`OPP`（过功率保护）
  - `6`：`OTP`（过温保护）
  - `99`：`OFF`（关闭输出）
- **有符号电流、功率与 SOC 计算（`update_derived`）**：
  - 当 `current_abs_a == 0`：`current_a = 0.0`，`power_w = 0.0`，`direction = "idle"`（静置）。
  - 当 `direction_code == 1`（充电）：`current_a = +current_abs_a`，`power_w = +power_abs_w`。
  - 当 `direction_code == 0`（放电）：`current_a = -current_abs_a`，`power_w = -power_abs_w`。
  - `soc_percent = round(clamp((remaining_capacity_ah / preset_capacity_ah) * 100.0, 0.0, 100.0), 1)`。
