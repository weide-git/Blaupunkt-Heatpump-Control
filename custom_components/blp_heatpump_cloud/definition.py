"""Wertet die Gerätebeschreibung des Herstellers aus."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Eigene Namen für den SPRSUN-eigenen Regler ("Chico"). Die Beschreibung des
# Herstellers verwechselt je nach Version Vor- und Rücklauf (0x000E = Eintritt).
CURATED = {
    "0x000E": "Rücklauf",
    "0x0012": "Vorlauf",
    "0x000F": "Warmwasser",
    "env_temp": "Außentemperatur",
    "0x001B": "Heißgas",
    "0x001E": "Verdichterfrequenz",
    "0x0023": "Verdichterstrom",
    "0x0026": "Lüfter 1",
    "heat_set_temp": "Heizsollwert P01",
    "water_heat_set_temp": "Warmwassersollwert P04",
    "coolheat_mode": "Betriebsart P06",
    "power_status": "Eingeschaltet",
    "0x0003_1": "Heizanforderung",
    "0x0003_7": "Abtauung",
    "0x0004_0": "Verdichter",
    "0x0006_6": "Pumpe",
    # Stützpunkte der Eco-Kurve (Außentemperatur), nur zur Anzeige.
    "0x0169": "E01 Eco-Außentemperatur 1",
    "0x016A": "E02 Eco-Außentemperatur 2",
    "0x016B": "E03 Eco-Außentemperatur 3",
    "0x016C": "E04 Eco-Außentemperatur 4",
    "0x016D": "E05 Eco-Außentemperatur Warmwasser 1",
    "0x016E": "E06 Eco-Außentemperatur Warmwasser 2",
    "0x016F": "E07 Eco-Außentemperatur Warmwasser 3",
    "0x0170": "E08 Eco-Außentemperatur Warmwasser 4",
    "0x0003_0": "Warmwasseranforderung",
    "0x0002_7": "SG-Ready Signal SG",
    "0x0002_8": "SG-Ready Signal EVU",
}
RETURN, FLOW = "0x000E", "0x0012"
SETPOINTS = ("coolheat_mode", "heat_set_temp", "water_heat_set_temp", "refd_set_temp")
FAULT_WORDS = ("fault", "failure", "error", "protect", "too high", "too low", "alarm")


@dataclass(frozen=True)
class Attribute:
    name: str
    title: str
    unit: str
    kind: str
    factor: float
    menu: dict[str, str]
    enabled: bool


def _german(attr: dict[str, Any], field: str) -> Any:
    return attr.get(f"{field}_ger") or attr.get(f"{field}_en") or attr.get(field)


def is_chico(definition: dict[str, Any]) -> bool:
    return "chico" in str(definition.get("name_en", "")).lower()


def _raw(definition: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for addr in definition.get("addrs", []) for a in addr.get("attrs", [])]


def _fault_pages(definition: dict[str, Any]) -> set[str]:
    return {
        str(page.get("page"))
        for page in definition.get("page_info", [])
        if "error" in str(page.get("name_en", "")).lower()
        or "fehler" in str(page.get("name_ger", "")).lower()
    }


def title(definition: dict[str, Any], name: str) -> str:
    for attr in _raw(definition):
        if attr.get("name") == name:
            return str(_german(attr, "show") or name).strip()
    return name


def attributes(definition: dict[str, Any]) -> dict[str, Attribute]:
    """Messwerte und Sollwerte, ohne die vielen einzelnen Fehlerbits."""
    curated = CURATED if is_chico(definition) else {}
    pages = _fault_pages(definition)
    result = {}
    for attr in _raw(definition):
        name = attr.get("name")
        if not name or (
            attr.get("rw") != "r" and name not in SETPOINTS and name not in curated
        ):
            continue
        kind = str(attr.get("type"))
        page = str(attr.get("remark", "")).removeprefix("P=").split(".")[0]
        english = str(attr.get("show_en", "")).lower()
        if name not in curated and kind == "bool":
            if page in pages or any(word in english for word in FAULT_WORDS):
                continue
        menu = _german(attr, "menu")
        result[name] = Attribute(
            name=name,
            title=curated.get(name) or str(_german(attr, "show") or name).strip(),
            unit=str(_german(attr, "unit") or "").strip(),
            kind=kind,
            factor=float((attr.get("fix") or {}).get("k") or 1),
            menu={str(k): str(v).strip() for k, v in menu.items()}
            if isinstance(menu, dict)
            else {},
            enabled=name in curated if curated else kind != "bool" or name in SETPOINTS,
        )
    return result
