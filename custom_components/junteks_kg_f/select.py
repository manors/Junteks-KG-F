"""Select platform for Junteks KG-F Coulomb Meter."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import JunteksCoordinator
from .const import DOMAIN
from .protocol import build_binary_command

BINARY_CMD_RELAY_NO = build_binary_command(0, 183)
BINARY_CMD_RELAY_NC = build_binary_command(1, 183)
ASCII_CMD_RELAY_NO = b":W34=1,0,0,\r\n"
ASCII_CMD_RELAY_NC = b":W34=1,2,1,\r\n"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Junteks KG-F select entities."""
    coordinator: JunteksCoordinator = hass.data[DOMAIN][entry.entry_id]
    address: str = entry.data[CONF_ADDRESS]
    async_add_entities([JunteksRelayModeSelect(coordinator, address, entry.title)])


class JunteksRelayModeSelect(
    CoordinatorEntity[JunteksCoordinator], SelectEntity
):
    """Select entity to configure relay mode on the Junteks KG-F."""

    _attr_has_entity_name = True
    _attr_translation_key = "relay_mode"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:electric-switch-closed"
    _attr_options = ["normally_open", "normally_closed"]

    def __init__(
        self,
        coordinator: JunteksCoordinator,
        address: str,
        device_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{address}_relay_mode"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=device_name,
        )

    @property
    def current_option(self) -> str | None:
        """Return the current relay mode option."""
        if not self.coordinator.data:
            return None
        mode = self.coordinator.data.relay_mode
        return mode if mode in self._attr_options else None

    async def async_select_option(self, option: str) -> None:
        """Change the relay mode."""
        if option == "normally_open":
            await self.coordinator.async_send_command(
                BINARY_CMD_RELAY_NO, ASCII_CMD_RELAY_NO
            )
        elif option == "normally_closed":
            await self.coordinator.async_send_command(
                BINARY_CMD_RELAY_NC, ASCII_CMD_RELAY_NC
            )
