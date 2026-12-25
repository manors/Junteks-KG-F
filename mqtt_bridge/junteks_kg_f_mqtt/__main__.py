"""Entry point for Junteks KG-F BLE-to-MQTT bridge."""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import signal
import sys

from .ble_client import (
    JunteksBleBridgeClient,
    is_ble_busy_error,
    is_device_not_found_error,
)
from .config import (
    BridgeConfig,
    load_config,
    save_discovery_version,
    save_runtime_options,
)
from .const import MIN_SHORT_CONN_INTERVAL
from .mqtt_client import NUMBER_BY_KEY, JunteksMqttBridge
from .protocol import JunteksData, build_binary_command

_LOGGER = logging.getLogger(__name__)

COMMANDS = {
    "output_on": (build_binary_command(0, 208), b":W10=1,2,1,\r\n"),
    "output_off": (build_binary_command(99, 208), b":W10=1,0,0,\r\n"),
    "zero_current": (build_binary_command(99, 164), b":W61=1,2,1,\r\n"),
    "clear_data": (build_binary_command(0, 163), b":W62=1,2,1,\r\n"),
    "factory_reset": (build_binary_command(0, 165), b":W35=1,2,1,\r\n"),
    "restart": (build_binary_command(0, 166), b""),
    "relay_no": (build_binary_command(0, 183), b":W34=1,0,0,\r\n"),
    "relay_nc": (build_binary_command(1, 183), b":W34=1,2,1,\r\n"),
    "rtu_off": (build_binary_command(0, 229), b""),
    "rtu_on": (build_binary_command(1, 229), b""),
}


async def run_bridge(cfg: BridgeConfig, config_path: str) -> None:
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    wakeup_event = asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    mqtt_bridge: JunteksMqttBridge | None = None

    def on_data(data: JunteksData) -> None:
        if mqtt_bridge:
            mqtt_bridge.publish_state(data)

    ble_client = JunteksBleBridgeClient(cfg.bluetooth, on_data=on_data)

    # Resolve MAC address upfront if set to "auto" so device_id is deterministic
    if not ble_client.resolved_address:
        while not stop_event.is_set():
            try:
                await ble_client.resolve_address()
                break
            except Exception as err:
                _LOGGER.warning("Initial BLE scan failed (%s), retrying in 10s...", err)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=10.0)
                except asyncio.TimeoutError:
                    pass
        if stop_event.is_set():
            return

    assert ble_client.resolved_address is not None
    device_id = cfg.device.id or ble_client.resolved_address.replace(":", "").lower()

    async def handle_command(action: str) -> None:
        if action.startswith("set_interval:"):
            raw_val = int(action.split(":", 1)[1])
            new_interval = max(1, min(3600, raw_val))
            new_keep = cfg.bluetooth.keep_connected
            if new_interval < MIN_SHORT_CONN_INTERVAL and not new_keep:
                new_keep = True
                _LOGGER.info(
                    "scan_interval=%ss < %ss: automatically enabling keep_connected",
                    new_interval,
                    MIN_SHORT_CONN_INTERVAL,
                )
            _LOGGER.info(
                "Updating scan_interval from HA: %ss (keep_connected=%s)",
                new_interval,
                new_keep,
            )
            await ble_client.apply_options(new_interval, new_keep)
            save_runtime_options(config_path, new_interval, new_keep)
            if mqtt_bridge:
                mqtt_bridge.publish_state(ble_client.parser.data)
            wakeup_event.set()
            return

        if action.startswith("set_keep_connected:"):
            new_keep = action.endswith(":1")
            new_interval = (
                cfg.bluetooth.scan_interval
                if new_keep
                else max(MIN_SHORT_CONN_INTERVAL, cfg.bluetooth.scan_interval)
            )
            _LOGGER.info(
                "Updating keep_connected from HA: keep_connected=%s, scan_interval=%ss",
                new_keep,
                new_interval,
            )
            await ble_client.apply_options(new_interval, new_keep)
            save_runtime_options(config_path, new_interval, new_keep)
            if mqtt_bridge:
                mqtt_bridge.publish_state(ble_client.parser.data)
            wakeup_event.set()
            return

        if action.startswith("set_number:"):
            _, key, val_str = action.split(":", 2)
            spec = NUMBER_BY_KEY.get(key)
            if not spec:
                return
            _, _, _, min_v, max_v, _, _, tag, scale, offset = spec
            clamped = max(min_v, min(max_v, float(val_str)))
            raw_val = max(0, int(round((clamped + offset) * scale)))
            bin_cmd = build_binary_command(raw_val, tag)
            _LOGGER.info("Setting %s = %s (raw=%d, tag=0x%02X)", key, clamped, raw_val, tag)
            try:
                await ble_client.send_command(bin_cmd, b"")
            except Exception as err:
                _LOGGER.error("Failed to set %s: %s", key, err)
            return

        cmds = COMMANDS.get(action)
        if not cmds:
            return
        _LOGGER.info("Executing command: %s", action)
        try:
            await ble_client.send_command(*cmds)
        except Exception as err:
            _LOGGER.error("Failed to execute command %s: %s", action, err)

    mqtt_bridge = JunteksMqttBridge(
        cfg=cfg,
        device_id=device_id,
        loop=loop,
        on_command=handle_command,
        on_discovery_migrated=lambda ver: save_discovery_version(config_path, ver),
    )
    mqtt_bridge.start()

    consecutive_failures = 0
    hard_failures = 0
    _LOGGER.info(
        "Bridge started (address=%s, interval=%ss, keep_connected=%s)",
        ble_client.resolved_address,
        cfg.bluetooth.effective_interval,
        cfg.bluetooth.keep_connected,
    )

    try:
        while not stop_event.is_set():
            last_err_busy = False
            try:
                await ble_client.poll_once()
                if consecutive_failures >= 3:
                    mqtt_bridge.publish_availability(True)
                consecutive_failures = 0
                hard_failures = 0
            except Exception as err:
                consecutive_failures += 1
                last_err_busy = is_ble_busy_error(err) or is_device_not_found_error(err)
                if not last_err_busy:
                    hard_failures += 1
                _LOGGER.warning(
                    "BLE poll failed (%d, hard=%d): %s",
                    consecutive_failures,
                    hard_failures,
                    err,
                )
                if consecutive_failures >= 3:
                    mqtt_bridge.publish_availability(False)
                if hard_failures >= 5:
                    if await ble_client.try_reset_usb_adapter():
                        hard_failures = 0

            wakeup_event.clear()
            interval = cfg.bluetooth.effective_interval
            if last_err_busy:
                # De-synchronize from concurrent BLE processes (e.g. bt-proxy)
                interval = 12.0 + random.uniform(2.0, 8.0)
            elif consecutive_failures > 0:
                interval = max(
                    interval,
                    min(60, 10 * consecutive_failures) + random.uniform(1.0, 5.0),
                )
            stop_task = asyncio.create_task(stop_event.wait())
            wake_task = asyncio.create_task(wakeup_event.wait())
            done, pending = await asyncio.wait(
                {stop_task, wake_task},
                timeout=interval,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
    finally:
        _LOGGER.info("Shutting down Junteks KG-F MQTT bridge...")
        await ble_client.close()
        mqtt_bridge.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Junteks KG-F BLE-to-MQTT Bridge")
    parser.add_argument(
        "-c",
        "--config",
        default="config.yaml",
        help="Path to YAML configuration file (default: config.yaml)",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        asyncio.run(run_bridge(cfg, args.config))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
