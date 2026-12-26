"""Auswahlfelder für Heizmodus (P06) und Modus (P07)."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device
from .const import SOURCE_CLOUD, SOURCE_LOCAL, SOURCE_LOCAL_APP
from .controls import SELECTS, SelectControl
from .definition import is_chico
from .entity import BlpEntity, add_dynamic
from .sensor import number


SOURCES = {
    SOURCE_CLOUD: "Cloud",
    SOURCE_LOCAL_APP: "Lokal mit App",
    SOURCE_LOCAL: "Nur lokal",
}


def build(hub: Hub, device: Device) -> Iterable[BlpEntity]:
    if is_chico(device.definition):
        yield SourceSelect(hub, device, "source")
        for control in SELECTS:
            if control.name in device.data:
                yield ControlSelect(hub, device, control)


async def async_setup_entry(
    hass: HomeAssistant, entry: BlpConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_dynamic(hass, entry, async_add_entities, build)


class SourceSelect(BlpEntity, SelectEntity):
    """Woher die Werte kommen; die Umstellung lädt die Integration neu."""

    _attr_name = "Datenquelle"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(SOURCES.values())
    _attr_icon = "mdi:lan-connect"

    @property
    def available(self) -> bool:
        return True

    @property
    def current_option(self) -> str:
        return SOURCES[self.hub.source]

    async def async_select_option(self, option: str) -> None:
        source = next(key for key, name in SOURCES.items() if name == option)
        if source == self.hub.source:
            return
        if source != SOURCE_CLOUD and self.hub.identity is None:
            raise HomeAssistantError("Bitte erst eine Cloud-Abfrage abwarten.")
        await self.hub.set_source(source)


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
