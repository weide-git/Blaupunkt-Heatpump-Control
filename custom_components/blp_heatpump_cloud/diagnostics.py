"""Diagnosedatei ohne Zugangsdaten, Token, MAC und Geräteschlüssel."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import BlpConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BlpConfigEntry
) -> dict[str, Any]:
    client = entry.runtime_data.client
    return {
        "source": entry.runtime_data.source,
        "connected": client.connected,
        "log": list(getattr(client, "log", [])),
        "available": client.available,
        "options": dict(entry.options),
        "traffic_bytes": client.traffic,
        "last_error": client.last_error,
        "messages": dict(client.messages),
        "writes": list(client.writes),
        "devices": [
            {
                "product_key": device.product_key,
                "definition": device.definition.get("name_en"),
                "version": device.definition.get("version"),
                "online": device.online,
                "alarm": device.alarm,
                "alarm_attrs": device.alarm_attrs,
                "last_data": device.last_data,
                "data": device.data,
            }
            for device in client.devices.values()
        ],
    }
