"""Binärsensoren."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .definition import Attribute, attributes
from .entity import BlpEntity, add_dynamic


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    yield OnlineSensor(hub, device, "online")
    if not device.data:
        return
    yield AlarmSensor(hub, device, "alarm")
    for attribute in attributes(device.definition).values():
        if attribute.kind == "bool" and attribute.name in device.data:
            yield AttributeBinarySensor(hub, device, attribute)


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class AttributeBinarySensor(BlpEntity, BinarySensorEntity):
    def __init__(self, hub: Hub, device: Device, attribute: Attribute) -> None:
        super().__init__(hub, device, attribute.name)
        self._name = attribute.name
        # Einige Kontakte melden laut Beschreibung 0 für "aktiv".
        self._inverted = attribute.menu.get("0", "").upper() == "YES"
        self._attr_name = attribute.title
        self._attr_entity_registry_enabled_default = attribute.enabled

    @property
    def is_on(self) -> bool | None:
        value = self.device.data.get(self._name)
        if value is None:
            return None
        return (str(value).lower() in ("1", "true", "1.0")) != self._inverted


class AlarmSensor(BlpEntity, BinarySensorEntity):
    _attr_name = "Störung"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return self.device.alarm


class OnlineSensor(BlpEntity, BinarySensorEntity):
    _attr_name = "Verbindung"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.hub.client.available and self.device.online
