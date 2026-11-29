"""Entry point for Junteks KG-F BLE-to-MQTT bridge."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys

from .ble_client import JunteksBleBridgeClient
from .config import BridgeConfig, load_config
from .mqtt_client import JunteksMqttBridge
from .protocol import JunteksData, build_binary_command

_LOGGER = logging.getLogger(__name__)

COMMANDS = {
    "output_on": (build_binary_command(0, 208), b":W10=1,2,1,\r\n"),
    "output_off": (build_binary_command(99, 208), b":W10=1,0,0,\r\n"),
    "zero_current": (build_binary_command(99, 164), b":W61=1,2,1,\r\n"),
    "clear_data": (build_binary_command(0, 163), b":W62=1,2,1,\r\n"),
}


async def run_bridge(cfg: BridgeConfig) -> None:
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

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
    )
    mqtt_bridge.start()

    consecutive_failures = 0
    interval = cfg.bluetooth.effective_interval
    _LOGGER.info(
        "Bridge started (address=%s, interval=%ss, keep_connected=%s)",
        ble_client.resolved_address,
        interval,
        cfg.bluetooth.keep_connected,
    )

    try:
        while not stop_event.is_set():
            try:
                await ble_client.poll_once()
                if consecutive_failures >= 3:
                    mqtt_bridge.publish_availability(True)
                consecutive_failures = 0
            except Exception as err:
                consecutive_failures += 1
                _LOGGER.warning(
                    "BLE poll failed (%d): %s", consecutive_failures, err
                )
                if consecutive_failures >= 3:
                    mqtt_bridge.publish_availability(False)

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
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
        asyncio.run(run_bridge(cfg))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
