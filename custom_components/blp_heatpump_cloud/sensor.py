"""Sensoren."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
import math

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfInformation, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .definition import FLOW, RETURN, Attribute, attributes, is_chico, title
from .entity import BlpEntity, add_dynamic

MEASUREMENT = SensorStateClass.MEASUREMENT
UNITS = {
    "℃": ("°C", SensorDeviceClass.TEMPERATURE, MEASUREMENT),
    "°C": ("°C", SensorDeviceClass.TEMPERATURE, MEASUREMENT),
    "Hz": ("Hz", SensorDeviceClass.FREQUENCY, MEASUREMENT),
    "HZ": ("Hz", SensorDeviceClass.FREQUENCY, MEASUREMENT),
    "V": ("V", SensorDeviceClass.VOLTAGE, MEASUREMENT),
    "A": ("A", SensorDeviceClass.CURRENT, MEASUREMENT),
    "bar": ("bar", SensorDeviceClass.PRESSURE, MEASUREMENT),
    "kW": ("kW", SensorDeviceClass.POWER, MEASUREMENT),
    "KW": ("kW", SensorDeviceClass.POWER, MEASUREMENT),
    "kWh": ("kWh", SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING),
    "%": ("%", None, MEASUREMENT),
    "rpm": ("rpm", None, MEASUREMENT),
    "P": (None, None, MEASUREMENT),
}


def number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if not device.data:
        return
    for attribute in attributes(device.definition).values():
        if attribute.kind != "bool" and attribute.name in device.data:
            yield AttributeSensor(hub, device, attribute)
    if is_chico(device.definition) and {FLOW, RETURN} <= device.data.keys():
        yield SpreadSensor(hub, device, "spread")
    yield FaultSensor(hub, device, "fault_text")
    yield LastDataSensor(hub, device, "last_data")
    yield TrafficSensor(hub, device, "traffic")


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class AttributeSensor(BlpEntity, SensorEntity):
    def __init__(self, hub: Hub, device: Device, attribute: Attribute) -> None:
        super().__init__(hub, device, attribute.name)
        self._attribute = attribute
        self._attr_name = attribute.title
        self._attr_entity_registry_enabled_default = attribute.enabled
        if attribute.menu:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(dict.fromkeys(attribute.menu.values()))
            return
        unit, device_class, state_class = UNITS.get(
            attribute.unit, (attribute.unit or None, None, None)
        )
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        if attribute.kind != "float":
            factor = attribute.factor
            self._attr_suggested_display_precision = (
                0 if factor >= 1 else 1 if factor >= 0.1 else 2
            )

    @property
    def native_value(self) -> str | float | None:
        value = self.device.data.get(self._attribute.name)
        if self._attribute.menu:
            if (parsed := number(value)) is None:
                return None
            return self._attribute.menu.get(str(int(parsed)))
        parsed = number(value)
        # Fehlende Fühler melden Werte weit außerhalb des Messbereichs.
        if (
            parsed is not None
            and self._attr_device_class == SensorDeviceClass.TEMPERATURE
            and not -60 <= parsed <= 200
        ):
            return None
        return parsed


class SpreadSensor(BlpEntity, SensorEntity):
    _attr_name = "Spreizung"
    _attr_native_unit_of_measurement = UnitOfTemperature.KELVIN
    _attr_state_class = MEASUREMENT
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        flow = number(self.device.data.get(FLOW))
        back = number(self.device.data.get(RETURN))
        return None if flow is None or back is None else round(flow - back, 1)


class FaultSensor(BlpEntity, SensorEntity):
    _attr_name = "Störungsmeldung"

    @property
    def native_value(self) -> str | None:
        if self.device.alarm is None:
            return None
        if not self.device.alarm:
            return "Keine"
        names = [title(self.device.definition, a) for a in self.device.alarm_attrs]
        return (", ".join(names) or "Unbekannt")[:255]


class LastDataSensor(BlpEntity, SensorEntity):
    _attr_name = "Letzte Daten"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return self.device.last_data is not None

    @property
    def native_value(self) -> datetime | None:
        last = self.device.last_data
        return datetime.fromtimestamp(int(last), UTC) if last else None


class TrafficSensor(BlpEntity, SensorEntity):
    """Geschätztes Datenvolumen des Plugins seit dem Start."""

    _attr_name = "Datenvolumen geschätzt"
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.MEGABYTES
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_suggested_display_precision = 1

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        return round(self.hub.client.traffic / 1e6, 2)
