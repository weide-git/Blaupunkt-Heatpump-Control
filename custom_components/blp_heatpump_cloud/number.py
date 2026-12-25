"""Zahlenfelder zum Einstellen."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .controls import HEAT_LIMIT, NUMBERS, NumberControl
from .definition import is_chico
from .entity import BlpEntity, add_dynamic
from .sensor import number


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if is_chico(device.definition):
        for control in NUMBERS:
            if control.name in device.data:
                yield ControlNumber(hub, device, control)


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class ControlNumber(BlpEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, hub: Hub, device: Device, control: NumberControl) -> None:
        super().__init__(hub, device, f"set_{control.name}")
        self._control = control
        self._attr_name = control.title
        self._attr_native_min_value = control.low
        self._attr_native_step = control.step
        self._attr_native_unit_of_measurement = control.unit

    @property
    def native_max_value(self) -> float:
        limit = number(self.device.data.get(HEAT_LIMIT))
        if self._control.heat_limited and limit is not None:
            return max(self._control.low, min(self._control.high, limit))
        return self._control.high

    @property
    def native_value(self) -> float | None:
        return number(self.device.setting(self._control.name))

    async def async_set_native_value(self, value: float) -> None:
        step = self._control.step
        value = round(value / step) * step
        await self._write(
            self._control.name, int(value) if value == int(value) else value
        )
