"""BLE client for Junteks KG-F running on Linux / BlueZ via bleak."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import os
import random
import shutil
import time
from typing import Any

from bleak import BleakClient, BleakError, BleakScanner

from .config import BluetoothConfig
from .const import (
    ASCII_CMD_READ_INFO,
    ASCII_CMD_READ_MEASUREMENT,
    ASCII_CMD_READ_SETTINGS,
    CHAR_NOTIFY_UUID,
    CHAR_WRITE_UUID,
    HANDSHAKE_CMD_BINARY,
)
from .protocol import JunteksData, JunteksProtocolParser

_LOGGER = logging.getLogger(__name__)


def is_ble_busy_error(err: BaseException) -> bool:
    """Return True if BlueZ indicates another connect/scan operation is in progress."""
    msg = str(err).lower()
    return "inprogress" in msg or "in progress" in msg or "already in progress" in msg


def is_device_not_found_error(err: BaseException) -> bool:
    """Return True if BlueZ has no cached D-Bus object for the target device."""
    msg = str(err).lower()
    return "not found" in msg


class JunteksBleBridgeClient:
    """Manage BLE connection, handshake, and parsing on BlueZ."""

    def __init__(
        self,
        cfg: BluetoothConfig,
        on_data: Callable[[JunteksData], None],
    ) -> None:
        self._cfg = cfg
        self._on_data = on_data
        self.parser = JunteksProtocolParser()
        self.resolved_address: str | None = (
            None if cfg.address.lower() in ("", "auto") else cfg.address.upper()
        )
        self._client: BleakClient | None = None
        self._last_usb_reset_time: float = 0.0
        self._lock = asyncio.Lock()
        self._rx_event = asyncio.Event()
        self._last_push_time = 0.0

    async def resolve_address(self) -> str:
        """Return configured MAC address or scan for the first BTG* device."""
        if self.resolved_address:
            return self.resolved_address

        _LOGGER.info("Scanning for Junteks KG-F (BTG*) BLE device...")
        scanner_kwargs: dict = {"timeout": 8.0}
        if self._cfg.adapter:
            scanner_kwargs["adapter"] = self._cfg.adapter

        devices = await BleakScanner.discover(**scanner_kwargs)
        for dev in devices:
            name = dev.name or ""
            if name.startswith("BTG"):
                self.resolved_address = dev.address.upper()
                _LOGGER.info(
                    "Found Junteks device: %s (%s)", name, self.resolved_address
                )
                return self.resolved_address

        raise BleakError("No BTG* device found during BLE scan")

    def _on_disconnected(self, _client: BleakClient) -> None:
        if self._cfg.keep_connected:
            _LOGGER.warning("BLE disconnected from %s", self.resolved_address)
        else:
            _LOGGER.debug("BLE disconnected from %s", self.resolved_address)
        self._client = None

    def _on_notify(self, _sender: int, data: bytearray) -> None:
        events = self.parser.feed(bytes(data))
        if events:
            self._rx_event.set()
            if self._cfg.keep_connected:
                now = time.monotonic()
                if now - self._last_push_time >= self._cfg.effective_interval:
                    self._last_push_time = now
                    self._on_data(self.parser.data)

    async def _connect_and_handshake(self) -> BleakClient:
        address = await self.resolve_address()
        _LOGGER.debug("Connecting to Junteks KG-F at %s", address)

        client_kwargs: dict = {
            "timeout": self._cfg.connect_timeout,
            "disconnected_callback": self._on_disconnected,
        }
        if self._cfg.adapter:
            client_kwargs["adapter"] = self._cfg.adapter

        target: Any = address
        client: BleakClient | None = None
        for attempt in range(3):
            client = BleakClient(target, **client_kwargs)
            try:
                await client.connect()
                break
            except Exception as err:
                if attempt >= 2:
                    raise
                if is_ble_busy_error(err):
                    delay = 3.0 + random.uniform(0.0, 2.0)
                    _LOGGER.debug(
                        "BlueZ busy connecting to %s (attempt %d/3), backing off %.1fs: %s",
                        address,
                        attempt + 1,
                        delay,
                        err,
                    )
                    await asyncio.sleep(delay)
                    continue
                if is_device_not_found_error(err):
                    _LOGGER.debug(
                        "Device %s not in BlueZ cache (attempt %d/3), scanning to refresh...",
                        address,
                        attempt + 1,
                    )
                    scan_kwargs: dict = {"timeout": 5.0}
                    if self._cfg.adapter:
                        scan_kwargs["adapter"] = self._cfg.adapter
                    found = await BleakScanner.find_device_by_address(
                        address, **scan_kwargs
                    )
                    if found is not None:
                        target = found
                    await asyncio.sleep(0.5)
                    continue
                raise

        assert client is not None

        try:
            await client.start_notify(CHAR_NOTIFY_UUID, self._on_notify)
            await asyncio.sleep(0.3)

            self._rx_event.clear()
            if self.parser.data.protocol_mode == "ascii":
                for cmd in (ASCII_CMD_READ_SETTINGS, ASCII_CMD_READ_MEASUREMENT):
                    await client.write_gatt_char(
                        CHAR_WRITE_UUID, cmd, response=False
                    )
                    await asyncio.sleep(0.2)
            else:
                _LOGGER.debug(
                    "Sending binary handshake: %s",
                    HANDSHAKE_CMD_BINARY.hex(" ").upper(),
                )
                await client.write_gatt_char(
                    CHAR_WRITE_UUID, HANDSHAKE_CMD_BINARY, response=False
                )

            try:
                await asyncio.wait_for(self._rx_event.wait(), timeout=2.5)
                await asyncio.sleep(0.35)
            except asyncio.TimeoutError:
                if self.parser.data.protocol_mode == "unknown":
                    _LOGGER.info(
                        "No binary response within 2.5s; probing ASCII RS485 protocol"
                    )
                    for cmd in (
                        ASCII_CMD_READ_INFO,
                        ASCII_CMD_READ_SETTINGS,
                        ASCII_CMD_READ_MEASUREMENT,
                    ):
                        await client.write_gatt_char(
                            CHAR_WRITE_UUID, cmd, response=False
                        )
                        await asyncio.sleep(0.25)

                    try:
                        await asyncio.wait_for(self._rx_event.wait(), timeout=2.5)
                        await asyncio.sleep(0.35)
                    except asyncio.TimeoutError:
                        _LOGGER.warning(
                            "Connected to %s but received no valid frames", address
                        )
        except BaseException:
            await self._safe_disconnect(client)
            raise

        return client

    async def _safe_disconnect(self, client: BleakClient | None) -> None:
        if not client or not client.is_connected:
            return
        try:
            _LOGGER.debug(
                "Releasing BLE connection to %s (is_connected=%s)",
                self.resolved_address,
                client.is_connected,
            )
            try:
                await asyncio.wait_for(
                    client.stop_notify(CHAR_NOTIFY_UUID), timeout=2.0
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.wait_for(client.disconnect(), timeout=10.0)
            _LOGGER.debug(
                "BLE connection released for %s (is_connected=%s)",
                self.resolved_address,
                client.is_connected,
            )
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.debug("Error during disconnect: %s", err)

    async def poll_once(self) -> JunteksData:
        """Fetch latest data via on-demand short connection or keep-alive."""
        async with self._lock:
            if self._cfg.keep_connected:
                if not (self._client and self._client.is_connected):
                    self._client = await self._connect_and_handshake()
                    self._on_data(self.parser.data)
                elif self.parser.data.protocol_mode == "ascii":
                    await self._client.write_gatt_char(
                        CHAR_WRITE_UUID,
                        ASCII_CMD_READ_MEASUREMENT,
                        response=False,
                    )
                    await asyncio.sleep(0.3)
                    self._on_data(self.parser.data)
                return self.parser.data

            client: BleakClient | None = None
            try:
                client = await self._connect_and_handshake()
                self._on_data(self.parser.data)
                return self.parser.data
            finally:
                await self._safe_disconnect(client)
                self._client = None

    async def _write_and_refresh(self, client: BleakClient, cmd: bytes) -> None:
        """Write a control command and wait for a fresh telemetry response."""
        await client.write_gatt_char(CHAR_WRITE_UUID, cmd, response=False)
        await asyncio.sleep(0.3)
        self._rx_event.clear()
        refresh_cmd = (
            ASCII_CMD_READ_MEASUREMENT
            if self.parser.data.protocol_mode == "ascii"
            else HANDSHAKE_CMD_BINARY
        )
        await client.write_gatt_char(CHAR_WRITE_UUID, refresh_cmd, response=False)
        try:
            await asyncio.wait_for(self._rx_event.wait(), timeout=2.0)
            await asyncio.sleep(0.25)
        except asyncio.TimeoutError:
            _LOGGER.debug("Timed out waiting for post-command state refresh")

    async def send_command(self, binary_cmd: bytes, ascii_cmd: bytes) -> None:
        """Send a control command and immediately publish refreshed state."""
        cmd = (
            ascii_cmd
            if self.parser.data.protocol_mode == "ascii"
            else binary_cmd
        )
        _LOGGER.debug("BLE TX (%d bytes): %s", len(cmd), cmd.hex(" ").upper())

        async with self._lock:
            if self._cfg.keep_connected:
                if not (self._client and self._client.is_connected):
                    self._client = await self._connect_and_handshake()
                self._last_push_time = 0.0
                await self._write_and_refresh(self._client, cmd)
                self._on_data(self.parser.data)
                return

            client: BleakClient | None = None
            try:
                client = await self._connect_and_handshake()
                await self._write_and_refresh(client, cmd)
                self._on_data(self.parser.data)
            finally:
                await self._safe_disconnect(client)
                self._client = None

    async def apply_options(self, scan_interval: int, keep_connected: bool) -> None:
        """Apply updated scan_interval and keep_connected options at runtime."""
        self._cfg.scan_interval = scan_interval
        self._cfg.keep_connected = keep_connected
        self._last_push_time = 0.0
        if not keep_connected:
            async with self._lock:
                await self._safe_disconnect(self._client)
                self._client = None

    async def _run_cmd(self, *args: str) -> None:
        """Run a system command asynchronously, ignoring missing binaries or non-zero exit."""
        if not args or shutil.which(args[0]) is None:
            return
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=15.0)
        if proc.returncode != 0 and stderr:
            _LOGGER.debug(
                "Command %s exited %d: %s",
                " ".join(args),
                proc.returncode,
                stderr.decode("utf-8", errors="replace").strip(),
            )

    async def _is_bluez_healthy(self) -> bool:
        """Probe BlueZ adapter and D-Bus scanner to verify whether bluetoothd is actually deadlocked."""
        if shutil.which("bluetoothctl") is not None:
            try:
                proc = await asyncio.create_subprocess_exec(
                    "bluetoothctl",
                    "show",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
                text = stdout.decode("utf-8", errors="replace")
                if proc.returncode != 0 or "Powered: yes" not in text:
                    _LOGGER.debug("BlueZ health check failed: adapter not powered/ready")
                    return False
            except Exception as err:
                _LOGGER.debug("BlueZ health check (bluetoothctl show) failed: %s", err)
                return False

        scan_kwargs: dict = {"timeout": 3.0}
        if self._cfg.adapter:
            scan_kwargs["adapter"] = self._cfg.adapter

        for attempt in range(2):
            try:
                await asyncio.wait_for(
                    BleakScanner.discover(**scan_kwargs), timeout=6.0
                )
                return True
            except Exception as err:
                if is_ble_busy_error(err) and attempt == 0:
                    await asyncio.sleep(2.0)
                    continue
                _LOGGER.debug("BlueZ health check (scanner) failed: %s", err)
                return False

        return False

    async def try_reset_usb_adapter(self, cooldown_s: float = 300.0) -> bool:
        """Restart bluetoothd service only after verifying BlueZ is genuinely unresponsive."""
        if not self._cfg.auto_reset_usb:
            return False

        now = time.monotonic()
        if self._last_usb_reset_time > 0 and (now - self._last_usb_reset_time) < cooldown_s:
            _LOGGER.debug("Skipping Bluetooth service restart (cooldown active)")
            return False

        if hasattr(os, "geteuid") and os.geteuid() != 0:
            _LOGGER.warning("Not running as root; cannot restart bluetooth service")
            return False

        if await self._is_bluez_healthy():
            _LOGGER.info(
                "Skipping Bluetooth service restart: BlueZ health check passed (device likely busy/unreachable)"
            )
            return False

        self._last_usb_reset_time = now
        _LOGGER.warning("BlueZ health check failed; restarting bluetooth service to recover...")
        try:
            await self._run_cmd("systemctl", "restart", "bluetooth")
            await asyncio.sleep(2.0)
            _LOGGER.info("Bluetooth service restart complete")
            return True
        except Exception as err:
            _LOGGER.error("Failed to restart bluetooth service: %s", err)
            return False

    async def close(self) -> None:
        await self._safe_disconnect(self._client)
        self._client = None
