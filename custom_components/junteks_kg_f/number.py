"""Number platform for Junteks KG-F Coulomb Meter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_ADDRESS,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import JunteksCoordinator
from .const import DOMAIN
from .protocol import JunteksData, build_binary_command


@dataclass(frozen=True, kw_only=True)
class JunteksNumberEntityDescription(NumberEntityDescription):
    """Describes a writable Junteks KG-F number entity."""

    value_fn: Callable[[JunteksData], float | int | None]
    tag: int
    scale: int = 1
    offset: int = 0


NUMBER_DESCRIPTIONS: tuple[JunteksNumberEntityDescription, ...] = (
    JunteksNumberEntityDescription(
        key="preset_capacity",
        translation_key="preset_capacity",
        native_unit_of_measurement="Ah",
        native_min_value=0.1,
        native_max_value=9999.9,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:battery-high",
        value_fn=lambda d: d.preset_capacity_ah,
        tag=176,
        scale=10,
    ),
    JunteksNumberEntityDescription(
        key="ovp",
        translation_key="ovp",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=NumberDeviceClass.VOLTAGE,
        native_min_value=0.0,
        native_max_value=120.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:flash-alert",
        value_fn=lambda d: d.ovp_v,
        tag=197,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="lvp",
        translation_key="lvp",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=NumberDeviceClass.VOLTAGE,
        native_min_value=0.0,
        native_max_value=120.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:battery-alert",
        value_fn=lambda d: d.lvp_v,
        tag=198,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="ocp",
        translation_key="ocp",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=NumberDeviceClass.CURRENT,
        native_min_value=0.0,
        native_max_value=600.0,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:current-dc",
        value_fn=lambda d: d.ocp_a,
        tag=199,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="ncp",
        translation_key="ncp",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=NumberDeviceClass.CURRENT,
        native_min_value=0.0,
        native_max_value=600.0,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:current-dc",
        value_fn=lambda d: d.ncp_a,
        tag=200,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="opp",
        translation_key="opp",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=NumberDeviceClass.POWER,
        native_min_value=0.0,
        native_max_value=99999.99,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:flash",
        value_fn=lambda d: d.opp_w,
        tag=201,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="otp",
        translation_key="otp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_min_value=0.0,
        native_max_value=120.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:thermometer-alert",
        value_fn=lambda d: d.otp_c,
        tag=177,
        scale=1,
        offset=100,
    ),
    JunteksNumberEntityDescription(
        key="ltp",
        translation_key="ltp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_min_value=-21.0,
        native_max_value=20.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:snowflake-alert",
        value_fn=lambda d: d.ltp_c,
        tag=227,
        scale=1,
        offset=100,
    ),
    JunteksNumberEntityDescription(
        key="protect_revert_time",
        translation_key="protect_revert_time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0.0,
        native_max_value=99.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:timer-refresh",
        value_fn=lambda d: d.protect_revert_time_s,
        tag=195,
        scale=1,
    ),
    JunteksNumberEntityDescription(
        key="delay_time",
        translation_key="delay_time",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0.0,
        native_max_value=99.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:timer-sand",
        value_fn=lambda d: d.delay_time_s,
        tag=194,
        scale=1,
    ),
    JunteksNumberEntityDescription(
        key="full_voltage",
        translation_key="full_voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=NumberDeviceClass.VOLTAGE,
        native_min_value=0.0,
        native_max_value=120.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:battery-check",
        value_fn=lambda d: d.full_voltage_v,
        tag=230,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="low_voltage",
        translation_key="low_voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=NumberDeviceClass.VOLTAGE,
        native_min_value=0.0,
        native_max_value=120.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:battery-outline",
        value_fn=lambda d: d.low_voltage_v,
        tag=231,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="full_current",
        translation_key="full_current",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=0.0,
        native_max_value=20.0,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:current-dc",
        value_fn=lambda d: d.full_current_pct,
        tag=232,
        scale=10,
    ),
    JunteksNumberEntityDescription(
        key="detect_time",
        translation_key="detect_time",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=NumberDeviceClass.DURATION,
        native_min_value=0.0,
        native_max_value=20.0,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:timer-outline",
        value_fn=lambda d: d.detect_time_min,
        tag=233,
        scale=10,
    ),
    JunteksNumberEntityDescription(
        key="voltage_cal",
        translation_key="voltage_cal",
        native_min_value=-10.0,
        native_max_value=10.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:tune-variant",
        value_fn=lambda d: d.voltage_cal,
        tag=178,
        scale=1,
        offset=100,
    ),
    JunteksNumberEntityDescription(
        key="current_cal",
        translation_key="current_cal",
        native_min_value=-25.0,
        native_max_value=25.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:tune-variant",
        value_fn=lambda d: d.current_cal,
        tag=179,
        scale=1,
        offset=100,
    ),
    JunteksNumberEntityDescription(
        key="temperature_cal",
        translation_key="temperature_cal",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=-5.0,
        native_max_value=5.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:thermometer-lines",
        value_fn=lambda d: d.temperature_cal,
        tag=180,
        scale=1,
        offset=100,
    ),
    JunteksNumberEntityDescription(
        key="discharge_capacity_ratio",
        translation_key="discharge_capacity_ratio",
        native_min_value=0.0,
        native_max_value=5.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:multiplication",
        value_fn=lambda d: d.discharge_capacity_ratio,
        tag=228,
        scale=100,
    ),
    JunteksNumberEntityDescription(
        key="current_ratio",
        translation_key="current_ratio",
        native_min_value=1.0,
        native_max_value=99.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:multiplication",
        value_fn=lambda d: d.current_ratio,
        tag=182,
        scale=1,
    ),
    JunteksNumberEntityDescription(
        key="device_address",
        translation_key="device_address",
        native_min_value=1.0,
        native_max_value=99.0,
        native_step=1.0,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:identifier",
        value_fn=lambda d: d.device_address,
        tag=196,
        scale=1,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Junteks KG-F number entities from a config entry."""
    coordinator: JunteksCoordinator = hass.data[DOMAIN][entry.entry_id]
    address: str = entry.data[CONF_ADDRESS]

    async_add_entities(
        JunteksNumberEntity(coordinator, description, address, entry.title)
        for description in NUMBER_DESCRIPTIONS
    )


class JunteksNumberEntity(
    CoordinatorEntity[JunteksCoordinator], NumberEntity
):
    """Representation of a writable Junteks KG-F number entity."""

    entity_description: JunteksNumberEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: JunteksCoordinator,
        description: JunteksNumberEntityDescription,
        address: str,
        device_name: str,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=device_name,
        )

    @property
    def native_value(self) -> float | None:
        """Return the current setting value."""
        if not self.coordinator.data:
            return None
        val = self.entity_description.value_fn(self.coordinator.data)
        return float(val) if val is not None else None

    async def async_set_native_value(self, value: float) -> None:
        """Write a new parameter value to the meter."""
        desc = self.entity_description
        min_v = desc.native_min_value if desc.native_min_value is not None else value
        max_v = desc.native_max_value if desc.native_max_value is not None else value
        clamped = max(min_v, min(max_v, value))
        raw_val = max(0, int(round((clamped + desc.offset) * desc.scale)))
        cmd = build_binary_command(raw_val, desc.tag)
        await self.coordinator.async_send_command(cmd)
