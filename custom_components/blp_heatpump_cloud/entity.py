"""Gemeinsame Basis und dynamisches Anlegen der Entitäten."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BlpConfigEntry, Hub
from .api import Device, WriteError
from .const import DOMAIN


class BlpEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: Hub, device: Device, key: str) -> None:
        self.hub = hub
        self.device = device
        self._attr_unique_id = f"{device.key}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.key)},
            name=device.name,
            manufacturer="Blaupunkt / SPRSUN",
            model=str(device.definition.get("name_en") or "") or None,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.hub.signal, self.async_write_ha_state
            )
        )

    @property
    def available(self) -> bool:
        return self.hub.client.available and self.device.online

    async def _write(self, name: str, value: int | float) -> None:
        try:
            await self.hub.client.write(self.device, name, value)
        except WriteError as err:
            raise HomeAssistantError(
                f"{self._attr_name} wurde nicht geändert: {err}"
            ) from err
        finally:
            self.async_write_ha_state()


@callback
def add_dynamic(
    hass: HomeAssistant,
    entry: BlpConfigEntry,
    async_add_entities: AddEntitiesCallback,
    build: Callable[[Hub, Device], Iterable[BlpEntity]],
) -> None:
    """Entitäten anlegen, sobald ein Gerät den jeweiligen Wert liefert."""
    hub = entry.runtime_data
    known: set[str] = set()

    @callback
    def check() -> None:
        new = []
        for device in hub.client.devices.values():
            for entity in build(hub, device):
                if entity.unique_id not in known:
                    known.add(entity.unique_id)
                    new.append(entity)
        if new:
            async_add_entities(new)

    entry.async_on_unload(async_dispatcher_connect(hass, hub.signal, check))
    check()
