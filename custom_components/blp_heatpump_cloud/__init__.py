"""BLP Heat Pump über die Hersteller-Cloud."""

from __future__ import annotations

from datetime import datetime
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from .api import CloudClient, CloudError
from .const import (
    CONF_POLL_MINUTES,
    CONF_SOURCE,
    CONF_VERIFY_WS,
    DEFAULT_POLL_MINUTES,
    DOMAIN,
    SOURCE_CLOUD,
    SOURCE_LOCAL_APP,
)
from .local import LocalClient

_LOGGER = logging.getLogger(__name__)
DEFINITION_MAX_AGE = 30 * 86400

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


class Hub:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self._cancel = None
        # Produkt und Schlüssel des Geräts, gemerkt für den lokalen Betrieb.
        self.identity: dict[str, str] | None = None
        self._identity_store: Store[dict[str, str]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}.device"
        )
        self.source: str = SOURCE_CLOUD
        self.client: CloudClient

    async def setup(self) -> None:
        """Datenquelle nach den Optionen auswählen."""
        entry, session = self.entry, async_get_clientsession(self.hass)
        self.identity = await self._identity_store.async_load()
        source = entry.options.get(CONF_SOURCE, SOURCE_CLOUD)
        if source != SOURCE_CLOUD and self.identity is None:
            _LOGGER.warning("Gerät noch unbekannt, daher zunächst über die Cloud")
            source = SOURCE_CLOUD
        self.source = source
        if source != SOURCE_CLOUD and self.identity:
            self.client = LocalClient(
                session,
                self.identity,
                source == SOURCE_LOCAL_APP,
                self._definition,
                self._schedule,
            )
            return
        self.client = CloudClient(
            session,
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
            entry.data.get(CONF_VERIFY_WS, True),
            self._definition,
            self._schedule,
            lambda: entry.async_start_reauth(self.hass),
            # Wird laufend neu gelesen, Änderungen brauchen keinen Neustart.
            lambda: 60 * self.poll_minutes,
        )

    async def set_source(self, source: str) -> None:
        if self.identity:
            # Muss vor dem Neuladen gespeichert sein.
            await self._identity_store.async_save(self.identity)
        options = {**self.entry.options, CONF_SOURCE: source}
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    @callback
    def _remember(self) -> None:
        if self.source != SOURCE_CLOUD or not self.client.devices:
            return
        device = next(iter(self.client.devices.values()))
        identity = {
            "key": device.key,
            "product_key": device.product_key,
            "name": device.name,
        }
        if identity != self.identity:
            self.identity = identity
            self._identity_store.async_delay_save(lambda: identity, 1)

    @property
    def poll_minutes(self) -> int:
        return self.entry.options.get(CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES)

    @callback
    def set_poll_minutes(self, minutes: int) -> None:
        options = {**self.entry.options, CONF_POLL_MINUTES: minutes}
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.client.wake()

    async def _definition(self, product_key: str) -> dict[str, Any]:
        """Beschreibung laden; bei Ausfall die zuletzt gespeicherte verwenden."""
        store: Store[dict[str, Any]] = Store(self.hass, 1, f"{DOMAIN}.{product_key}")
        cached = await store.async_load()
        # Die Datei ist groß, daher nur gelegentlich neu laden.
        if cached and time.time() - cached.get("_fetched", 0) < DEFINITION_MAX_AGE:
            return cached
        try:
            definition = await self.client.fetch_definition(product_key)
        except CloudError:
            if cached:
                return cached
            raise
        definition["_fetched"] = time.time()
        await store.async_save(definition)
        return definition

    @callback
    def _schedule(self) -> None:
        if self._cancel is None:
            self._cancel = async_call_later(self.hass, 1, self._send)

    @callback
    def _send(self, _now: datetime) -> None:
        self._cancel = None
        self._remember()
        async_dispatcher_send(self.hass, self.signal)

    @callback
    def stop(self) -> None:
        if self._cancel:
            self._cancel()
            self._cancel = None


type BlpConfigEntry = ConfigEntry[Hub]


async def async_setup_entry(hass: HomeAssistant, entry: BlpConfigEntry) -> bool:
    hub = entry.runtime_data = Hub(hass, entry)
    await hub.setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Wird beim Entladen von Home Assistant automatisch abgebrochen.
    entry.async_create_background_task(hass, hub.client.run(), f"{DOMAIN} cloud")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BlpConfigEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data.stop()
    return ok
