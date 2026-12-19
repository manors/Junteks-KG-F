"""Configuration loader for Junteks KG-F MQTT Bridge."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

import yaml

from .const import (
    DEFAULT_KEEP_CONNECTED,
    DEFAULT_SCAN_INTERVAL,
    MIN_SHORT_CONN_INTERVAL,
)


@dataclass
class BluetoothConfig:
    address: str = "auto"
    scan_interval: int = DEFAULT_SCAN_INTERVAL
    keep_connected: bool = DEFAULT_KEEP_CONNECTED
    connect_timeout: float = 12.0
    adapter: str | None = None
    auto_reset_usb: bool = True

    @property
    def effective_interval(self) -> int:
        if self.keep_connected:
            return max(1, self.scan_interval)
        return max(MIN_SHORT_CONN_INTERVAL, self.scan_interval)


@dataclass
class MqttConfig:
    host: str = "127.0.0.1"
    port: int = 1883
    username: str = ""
    password: str = ""
    discovery_prefix: str = "homeassistant"
    topic_prefix: str = "junteks_kg_f"
    client_id: str | None = None


@dataclass
class DeviceConfig:
    name: str = "Junteks KG-F"
    id: str = ""


DISCOVERY_SCHEMA_VERSION = 2


@dataclass
class BridgeConfig:
    bluetooth: BluetoothConfig = field(default_factory=BluetoothConfig)
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    device: DeviceConfig = field(default_factory=DeviceConfig)
    log_level: str = "INFO"
    discovery_version: int = 0


def load_config(path: str | Path) -> BridgeConfig:
    """Load YAML configuration from file."""
    with open(path, "r", encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}

    bt_raw = raw.get("bluetooth", {}) or {}
    mqtt_raw = raw.get("mqtt", {}) or {}
    dev_raw = raw.get("device", {}) or {}
    log_raw = raw.get("logging", {}) or {}

    bt_cfg = BluetoothConfig(
        address=str(bt_raw.get("address", "auto")).strip(),
        connect_timeout=float(bt_raw.get("connect_timeout", 12.0)),
        adapter=bt_raw.get("adapter") or None,
        auto_reset_usb=bool(bt_raw.get("auto_reset_usb", True)),
    )

    mqtt_cfg = MqttConfig(
        host=str(mqtt_raw.get("host", "127.0.0.1")),
        port=int(mqtt_raw.get("port", 1883)),
        username=str(mqtt_raw.get("username", "") or ""),
        password=str(mqtt_raw.get("password", "") or ""),
        discovery_prefix=str(mqtt_raw.get("discovery_prefix", "homeassistant")).rstrip("/"),
        topic_prefix=str(mqtt_raw.get("topic_prefix", "junteks_kg_f")).rstrip("/"),
        client_id=mqtt_raw.get("client_id") or None,
    )

    dev_cfg = DeviceConfig(
        name=str(dev_raw.get("name", "Junteks KG-F")),
        id=str(dev_raw.get("id", "") or "").strip(),
    )

    cfg = BridgeConfig(
        bluetooth=bt_cfg,
        mqtt=mqtt_cfg,
        device=dev_cfg,
        log_level=str(log_raw.get("level", "INFO")).upper(),
    )

    runtime_file = _runtime_options_path(path)
    if runtime_file.exists():
        try:
            rt = json.loads(runtime_file.read_text(encoding="utf-8"))
            if "scan_interval" in rt:
                cfg.bluetooth.scan_interval = int(rt["scan_interval"])
            if "keep_connected" in rt:
                cfg.bluetooth.keep_connected = bool(rt["keep_connected"])
            if "discovery_version" in rt:
                cfg.discovery_version = int(rt["discovery_version"])
        except Exception:
            pass

    return cfg


def _runtime_options_path(config_path: str | Path) -> Path:
    return Path(config_path).resolve().parent / ".runtime_options.json"


def _update_runtime_json(config_path: str | Path, updates: dict[str, Any]) -> None:
    runtime_file = _runtime_options_path(config_path)
    data: dict[str, Any] = {}
    if runtime_file.exists():
        try:
            data = json.loads(runtime_file.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data.update(updates)
    runtime_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_runtime_options(
    config_path: str | Path, scan_interval: int, keep_connected: bool
) -> None:
    """Persist runtime-adjusted options next to config.yaml without altering it."""
    _update_runtime_json(
        config_path,
        {
            "scan_interval": scan_interval,
            "keep_connected": keep_connected,
        },
    )


def save_discovery_version(config_path: str | Path, version: int) -> None:
    """Persist completed MQTT Discovery schema migration version."""
    _update_runtime_json(config_path, {"discovery_version": version})
