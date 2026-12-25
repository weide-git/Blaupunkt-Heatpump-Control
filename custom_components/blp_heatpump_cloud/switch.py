"""Ein/Aus-Schalter."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device, same_value
from .controls import POWER
from .definition import is_chico
from .entity import BlpEntity, add_dynamic


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if is_chico(device.definition) and POWER in device.data:
        yield PowerSwitch(hub, device, f"set_{POWER}")


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class PowerSwitch(BlpEntity, SwitchEntity):
    _attr_name = "Ein/Aus"

    @property
    def is_on(self) -> bool | None:
        value = self.device.setting(POWER)
        return None if value is None else same_value(value, 1)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(POWER, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(POWER, 0)
