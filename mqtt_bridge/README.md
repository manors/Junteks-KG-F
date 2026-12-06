# Junteks KG-F MQTT Bridge (Armbian / Linux)

适用于 **Cubieboard 1 (Armbian)** 或任何带蓝牙适配器的 Linux 主机，通过 `bleak`（BlueZ）采集 Junteks KG-F 库仑计数据，并利用 **Home Assistant MQTT Discovery** 自动注册全部传感器、诊断参数、输出开关及清零按钮。

## 特性

- 支持配置 `address: "auto"` 自动扫描第一个 `BTG*` 设备，或直接填写 MAC 地址。
- 默认采用**按需短连接**（60 秒刷新一次，收齐数据后立即断开，手机 App 随时可连；最小间隔限制 15 秒防止拖垮蓝牙适配器）。
- 开启 `keep_connected: true` 时支持 1–14 秒高频实时推送。
- 与 Home Assistant 原生自定义集成共用同一套协议解析逻辑，实体、单位、正负号（充电正/放电负）完全一致。

## 部署步骤（Cubieboard 1 / Armbian，Python 3.13）

### 1. 确认蓝牙适配器正常

```bash
bluetoothctl show
bluetoothctl --timeout 5 scan on   # 确认能扫到 BTGxxx 设备
```

### 2. 安装依赖与下载代码（无需 pip / venv）

Armbian (Debian/Ubuntu) 软件源已内置所需依赖，直接用 `apt` 安装即可：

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

填写你的 MQTT Broker 地址/账号，以及库仑计蓝牙 MAC（或保持 `auto`）。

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

### 6. 稳定性建议（防止 USB 蓝牙适配器死锁）

1. 编辑 `/lib/systemd/system/bluetooth.service`，在 `ExecStart=` 行末尾添加 ` --noplugin=deviceinfo,battery,gap` 减少无用的自动读取。
2. 执行 `systemctl daemon-reload && systemctl restart bluetooth` 重启蓝牙服务。
