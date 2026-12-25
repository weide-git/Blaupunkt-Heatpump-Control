"""Auswahlfeld für P07."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .controls import FAN_MODE, FAN_MODES
from .definition import is_chico
from .entity import BlpEntity, add_dynamic
from .sensor import number


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if is_chico(device.definition) and FAN_MODE in device.data:
        yield ModeSelect(hub, device, f"set_{FAN_MODE}")


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class ModeSelect(BlpEntity, SelectEntity):
    _attr_name = "P07 Modus"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(FAN_MODES.values())

    @property
    def current_option(self) -> str | None:
        value = number(self.device.setting(FAN_MODE))
        return None if value is None else FAN_MODES.get(int(value))

    async def async_select_option(self, option: str) -> None:
        value = next(key for key, name in FAN_MODES.items() if name == option)
        await self._write(FAN_MODE, value)
