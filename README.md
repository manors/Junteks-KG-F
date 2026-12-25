<p align="center">
  <img src="custom_components/junteks_kg_f/brand/icon.png" alt="Junteks KG-F Coulomb Meter" width="128" />
</p>

<p align="center">
  <a href="#english">English</a> | <a href="#简体中文">简体中文</a> | <a href="PROTOCOL.md">Protocol Spec (协议文档)</a>
</p>

---

<a id="english"></a>

# Junteks KG-F Coulomb Meter (Home Assistant Integration & MQTT Bridge)

Open-source Home Assistant integration and standalone Linux BLE-to-MQTT bridge for **Junteks KG-F series** (KG110F / KG140F / KG160F, etc.) Bluetooth battery coulomb meters.

This repository provides **two deployment options** sharing the exact same protocol parser (`protocol.py` & `const.py`):
1. **Home Assistant Native Integration** (`custom_components/junteks_kg_f/`) — Works directly with **ESP32 Bluetooth Proxy** (ESPHome) or a local Home Assistant Bluetooth adapter.
2. **Standalone BLE-to-MQTT Bridge** (`mqtt_bridge/`) — Designed for a separate Linux / Armbian SBC (e.g. Cubieboard 1 / Raspberry Pi) with a USB Bluetooth adapter, publishing entities via **Home Assistant MQTT Discovery**.

---

## Features

- **Auto Discovery**: Automatically discovers nearby `BTG*` / `FFF0` Junteks BLE devices via Home Assistant Bluetooth / ESP32 Bluetooth Proxy (or `address: "auto"` in MQTT bridge), or configure manually by MAC address.
- **Dual Protocol Support**:
  - **Binary BCD Protocol** (default, active push from newer firmware, full parameter read/write)
  - **ASCII RS485 Passthrough Protocol** (automatic fallback for older firmware)
  - See [PROTOCOL.md](PROTOCOL.md) for the full reverse-engineered protocol specification.
- **Flexible BLE Connection Modes**:
  - **On-demand short connection (default)**: Connects only during refresh (minimum `15`s) and disconnects immediately so your phone app can still connect.
  - **Keep Bluetooth connected**: Optional persistent connection for `1–14`s high-frequency updates.
- **Sensors (15)**:
  - Voltage (V), Current (A, `+` charging / `-` discharging), Power (W, `+` charging / `-` discharging)
  - Battery Level / SOC (%), Remaining Capacity (Ah), Cumulative Capacity (Ah), Energy (kWh)
  - External Temperature (°C), Runtime (s), Remaining Time (min), Internal Resistance (mΩ)
  - Output / Protection State (`ON`, `OFF`, `OVP`, `OCP`, `LVP`, `NCP`, `OPP`, `OTP`)
  - Current Direction (`charging`, `discharging`, `idle`)
  - Diagnostics: Protocol Mode, Baud Rate (`bps`)
- **Writable Parameters (`number`, 20)**:
  - Preset Capacity (`Ah`), Device Address (`1–99`)
  - Protection thresholds: `OVP`, `LVP`, `OCP`, `NCP`, `OPP`, `OTP`, `LTP` (`-21 °C` = disabled), Protection Revert Time, Protection Delay Time
  - Full/Empty detection: Full Charge Voltage, Empty Battery Voltage, Full Charge Current Ratio, Full/Empty Detect Time
  - Calibration & Ratios: Voltage Calibration, Current Calibration, Temperature Calibration, Discharge Capacity Ratio, Current Ratio
- **Controls (`switch` / `select` / `button`)**:
  - Switches: **Output & Data Recording**, **RTU Protocol Mode**
  - Select: **Relay Mode** (`Normally Open` / `Normally Closed`)
  - Buttons: **Restart Meter** (enabled by default); **Zero Current**, **Clear Accumulated Data**, **Factory Reset** (disabled by default in Entity Registry for safety)

---

## Option 1: Home Assistant Native Integration

### Installation via HACS (Recommended)

1. Make sure [HACS](https://hacs.xyz/) is installed in your Home Assistant instance.
2. Open **HACS** -> **Integrations** -> click the three-dots menu (`⋮`) in the top-right corner -> **Custom repositories**.
3. Enter the repository URL:
   ```text
   https://github.com/manors/Junteks-KG-F
   ```
   Select **Integration** as the **Category**, then click **Add**.
4. Search for **Junteks KG-F Coulomb Meter** in HACS and click **Download**.
5. **Restart Home Assistant** to load the new integration.
6. Go to **Settings** -> **Devices & Services**:
   - If your meter is within Bluetooth / ESP32 Proxy range, it should appear under **Discovered** — click **Configure** to add it.
   - Otherwise, click **Add Integration**, search for **Junteks KG-F Coulomb Meter**, and select the device or enter its Bluetooth MAC address.

### Manual Installation

1. Download or clone this repository and copy `custom_components/junteks_kg_f` into your Home Assistant `<config>/custom_components/` directory.
2. **Restart Home Assistant**.
3. Go to **Settings** -> **Devices & Services** -> **Add Integration** and search for **Junteks KG-F Coulomb Meter**.

### Configuration Options

After adding the integration, click **Configure** on the integration card to adjust:
- **Refresh interval (`1–3600` seconds)**: Default `60`s (minimum `15`s in on-demand short-connection mode).
- **Keep Bluetooth connected**: Enable to allow `1–14`s refresh intervals (blocks simultaneous connections from the phone app).

---

## Option 2: Standalone BLE-to-MQTT Bridge (Linux / Armbian)

Ideal for **Cubieboard 1 (Armbian)**, **Raspberry Pi**, or any Linux host with a USB Bluetooth adapter using `bleak` (BlueZ) and **Home Assistant MQTT Discovery**.

### 1. Verify Bluetooth Adapter

```bash
bluetoothctl show
bluetoothctl --timeout 5 scan on   # Confirm BTGxxx device is visible
```

### 2. Install Dependencies & Clone Repository (No `pip` / `venv` needed on Debian/Armbian)

```bash
sudo apt update
sudo apt install -y python3-bleak python3-paho-mqtt python3-yaml git

sudo mkdir -p /opt/Junteks-KG-F
sudo chown $USER:$USER /opt/Junteks-KG-F
git clone https://github.com/manors/Junteks-KG-F.git /opt/Junteks-KG-F
cd /opt/Junteks-KG-F/mqtt_bridge
```

### 3. Configure `config.yaml`

```bash
cp config.example.yaml config.yaml
nano config.yaml
```

Fill in your MQTT Broker host/credentials and the meter's Bluetooth MAC address (or keep `"auto"` to connect to the first `BTG*` device found).

### 4. Test Run in Foreground

```bash
python3 -m junteks_kg_f_mqtt -c config.yaml
```

Once you see `Published Home Assistant MQTT Discovery payloads`, open Home Assistant **Settings -> Devices & Services -> MQTT** to view the auto-discovered `Junteks KG-F` device.

### 5. Enable `systemd` Auto-Start

```bash
sudo cp junteks-kg-f.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now junteks-kg-f
sudo journalctl -u junteks-kg-f -f
```

---

<a id="简体中文"></a>

# Junteks KG-F 库仑计（Home Assistant 原生集成 & MQTT 桥接服务）

适用于 **Junteks KG-F 系列**（KG110F / KG140F / KG160F 等）蓝牙电池库仑计的开源 Home Assistant 集成与独立 Linux BLE-to-MQTT 桥接服务。

本仓库提供**两种部署方式**，共用同一套协议解析核心（`protocol.py` & `const.py`）：
1. **Home Assistant 原生集成**（`custom_components/junteks_kg_f/`）—— 配合 **ESP32 蓝牙代理（ESPHome Bluetooth Proxy）** 或 HA 本机蓝牙适配器直接使用。
2. **独立 BLE-to-MQTT 桥接服务**（`mqtt_bridge/`）—— 适用于 **Cubieboard 1 (Armbian)**、树莓派或任何带 USB 蓝牙适配器的 Linux 主机，通过 **Home Assistant MQTT Discovery** 自动注册全部实体。

---

## 功能特性

- **蓝牙自动发现**：通过 Home Assistant 蓝牙 / ESP32 蓝牙代理（或 MQTT 桥接中的 `address: "auto"`）自动发现附近的 `BTG*` / `FFF0` 设备，也支持手动填写 MAC 地址。
- **双协议自动兼容**：
  - **二进制 BCD 协议**（默认，支持新固件主动推送与全部参数读写）
  - **ASCII RS485 透传协议**（老固件自动回退兼容）
  - 完整逆向协议说明请参见 [PROTOCOL.md](PROTOCOL.md)。
- **灵活的蓝牙连接模式**：
  - **按需短连接（默认）**：仅在刷新时建连（最小间隔 `15` 秒），收齐数据后立即断开，手机 App 随时可连。
  - **保持蓝牙长连接**：开启后支持 `1–14` 秒高频实时刷新（开启期间手机 App 无法同时连接）。
- **只读传感器（15 个）**：
  - 实时电量：电压（V）、电流（A，充电为正 `+` / 放电为负 `-`）、功率（W，充电为正 `+` / 放电为负 `-`）
  - 容量与电能：剩余电量 SOC（%）、剩余容量（Ah）、累计容量（Ah）、累计电能（kWh）
  - 温度与状态：外部温度（°C）、运行时间（s）、续航时间（min）、电池内阻（mΩ）
  - 状态枚举：输出/保护状态（`ON`、`OFF`、`OVP`、`OCP`、`LVP`、`NCP`、`OPP`、`OTP`）、电流方向（充电 / 放电 / 静置）
  - 诊断信息：通讯协议模式、串口波特率（`bps`）
- **可写参数（`number`，20 个）**：
  - 基础参数：预设容量（Ah）、设备通讯地址（1–99）
  - 保护阈值：过压（OVP）、欠压（LVP）、放电过流（OCP）、充电过流（NCP）、过功率（OPP）、过温（OTP）、低温（LTP，`-21 °C` 表示关闭）、保护恢复时间、保护延迟时间
  - 满电/亏电检测：满电电压、亏电电压、满电电流比例、满电/亏电检测时间
  - 校准与倍率：电压校准微调、电流校准微调、温度校准微调、放电容量倍数、电流倍数
- **控制实体（`switch` / `select` / `button`）**：
  - 开关：输出与数据记录开关、RTU 协议模式
  - 下拉选择：继电器类型（常开 / 常闭）
  - 按钮：重启库仑计（默认启用）；电流归零、累计数据清零、恢复出厂设置（为防误触，默认在实体注册表中禁用，按需在 HA 中手动启用）

---

## 方式一：Home Assistant 原生集成

### 通过 HACS 安装（推荐）

1. 确保 Home Assistant 已安装 [HACS](https://hacs.xyz/)。
2. 打开 **HACS** -> **集成（Integrations）** -> 点击右上角三点菜单（`⋮`）-> **自定义存储库（Custom repositories）**。
3. 填写存储库 URL：
   ```text
   https://github.com/manors/Junteks-KG-F
   ```
   **类别（Category）** 选择 **集成（Integration）**，点击 **添加（Add）**。
4. 在 HACS 中搜索 **Junteks KG-F Coulomb Meter** 并点击 **下载（Download）**。
5. **重启 Home Assistant** 使集成生效。
6. 前往 **设置** -> **设备与服务**：
   - 若设备在蓝牙 / ESP32 代理覆盖范围内，系统会自动发现，点击 **配置** 即可添加。
   - 若未自动出现，点击右下角 **添加集成**，搜索 **Junteks KG-F Coulomb Meter**，选择设备或手动输入蓝牙 MAC 地址完成添加。

### 手动安装

1. 下载或克隆本仓库，将 `custom_components/junteks_kg_f` 目录复制到 Home Assistant 配置目录下的 `<config>/custom_components/` 中。
2. **重启 Home Assistant**。
3. 前往 **设置** -> **设备与服务** -> **添加集成**，搜索 **Junteks KG-F Coulomb Meter** 并按提示完成配置。

### 参数配置说明

添加集成后，可在集成卡片点击 **配置** 调整以下选项：
- **刷新间隔（1–3600 秒）**：默认 `60` 秒；按需短连接模式下最小为 `15` 秒。
- **保持蓝牙长连接**：开启后允许设置 `1–14` 秒高频刷新（会独占蓝牙连接）。

---

## 方式二：独立 BLE-to-MQTT 桥接服务（Linux / Armbian）

适用于 **Cubieboard 1 (Armbian)**、**树莓派** 或任何带蓝牙适配器的 Linux 主机，通过 `bleak`（BlueZ）采集数据并利用 **Home Assistant MQTT Discovery** 自动注册全部实体。

### 1. 确认蓝牙适配器正常

```bash
bluetoothctl show
bluetoothctl --timeout 5 scan on   # 确认能扫到 BTGxxx 设备
```

### 2. 安装依赖与下载代码（无需 pip / venv）

Armbian / Debian 软件源已内置所需依赖，直接用 `apt` 安装即可：

```bash
sudo apt update
sudo apt install -y python3-bleak python3-paho-mqtt python3-yaml git

sudo mkdir -p /opt/Junteks-KG-F
sudo chown $USER:$USER /opt/Junteks-KG-F
git clone https://github.com/manors/Junteks-KG-F.git /opt/Junteks-KG-F
cd /opt/Junteks-KG-F/mqtt_bridge
```

### 3. 编写配置文件

```bash
cp config.example.yaml config.yaml
nano config.yaml
```

填写你的 MQTT Broker 地址/账号，以及库仑计蓝牙 MAC（或保持 `auto` 自动扫描第一个 `BTG*` 设备）。

### 4. 前台试运行

```bash
python3 -m junteks_kg_f_mqtt -c config.yaml
```

观察日志出现 `Published Home Assistant MQTT Discovery payloads` 后，打开 Home Assistant 的 **设置 → 设备与服务 → MQTT** 即可看到自动发现的 `Junteks KG-F` 设备。

### 5. 配置 systemd 开机自启

```bash
sudo cp junteks-kg-f.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now junteks-kg-f
sudo journalctl -u junteks-kg-f -f
```
