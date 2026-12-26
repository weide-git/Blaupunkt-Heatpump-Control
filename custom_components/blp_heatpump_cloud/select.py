"""Auswahlfelder für Heizmodus (P06) und Modus (P07)."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .controls import SELECTS, SelectControl
from .definition import is_chico
from .entity import BlpEntity, add_dynamic
from .sensor import number


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if is_chico(device.definition):
        for control in SELECTS:
            if control.name in device.data:
                yield ControlSelect(hub, device, control)


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class ControlSelect(BlpEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub: Hub, device: Device, control: SelectControl) -> None:
        super().__init__(hub, device, f"set_{control.name}")
        self._control = control
        self._attr_name = control.title
        self._attr_options = list(control.options.values())

    @property
    def current_option(self) -> str | None:
        value = number(self.device.setting(self._control.name))
        return None if value is None else self._control.options.get(int(value))

    async def async_select_option(self, option: str) -> None:
        value = next(k for k, name in self._control.options.items() if name == option)
        await self._write(self._control.name, value)
