"""Schalter für Ein/Aus und die SG-Ready-Funktion."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device, same_value
from .controls import POWER, SG_READY
from .definition import is_chico
from .entity import BlpEntity, add_dynamic


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if not is_chico(device.definition):
        return
    if POWER in device.data:
        yield ControlSwitch(hub, device, POWER, "Ein/Aus")
    # Nur neuere Regler kennen SG-Ready. Standardmäßig deaktiviert.
    if SG_READY in device.data:
        entity = ControlSwitch(hub, device, SG_READY, "SG-Ready-Funktion")
        entity._attr_entity_category = EntityCategory.CONFIG
        entity._attr_entity_registry_enabled_default = False
        yield entity


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class ControlSwitch(BlpEntity, SwitchEntity):
    def __init__(self, hub: Hub, device: Device, name: str, title: str) -> None:
        super().__init__(hub, device, f"set_{name}")
        self._name = name
        self._attr_name = title

    @property
    def is_on(self) -> bool | None:
        value = self.device.setting(self._name)
        return None if value is None else same_value(value, 1)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(self._name, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(self._name, 0)
