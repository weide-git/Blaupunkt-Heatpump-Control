"""Freigegebene Einstellungen. Alles, was hier fehlt, ist nicht schreibbar."""

from __future__ import annotations

from dataclasses import dataclass

POWER = "power"
FAN_MODE = "0x0190"
# "Test" (3) gibt es am Regler auch, es wird bewusst nicht angeboten.
FAN_MODES = {0: "Normal", 1: "Energiesparmodus", 2: "Nacht"}
# F54: am Regler eingestellte Obergrenze für Heizwasser.
HEAT_LIMIT = "0x01B8"


@dataclass(frozen=True)
class NumberControl:
    name: str
    title: str
    low: float
    high: float
    step: float
    unit: str
    heat_limited: bool = False


NUMBERS = (
    NumberControl("heat_set_temp", "P01 Heizsollwert einstellen", 20, 50, 0.5, "°C", True),
    NumberControl("0x00C6", "P03 Schaltdifferenz", 2, 10, 1, "K"),
    *(
        NumberControl(
            f"0x{0x0175 + i:04X}", f"E{13 + i} Eco-Heiztemperatur {i + 1}",
            20, 50, 0.5, "°C", True,
        )
        for i in range(4)
    ),
    *(
        NumberControl(
            f"0x{0x0135 + i:04X}", f"R{42 + i} Eco-Heizfrequenz {i + 1}",
            30, 110, 1, "Hz",
        )
        for i in range(8)
    ),
)
