"""Freigegebene Einstellungen. Alles, was hier fehlt, ist nicht schreibbar."""

from __future__ import annotations

from dataclasses import dataclass

POWER = "power"
SG_READY = "0x0346"
# F54: am Regler eingestellte Obergrenze für Heizwasser.
HEAT_LIMIT = "0x01B8"
# E01 bis E04: Außentemperaturen der Eco-Heizkurve, müssen aufsteigend sein.
ECO_OUTSIDE = ("0x0169", "0x016A", "0x016B", "0x016C")


@dataclass(frozen=True)
class SelectControl:
    name: str
    title: str
    options: dict[int, str]


SELECTS = (
    # Kühlen (2 und 4) bietet der Regler auch an, es wird bewusst weggelassen.
    SelectControl(
        "coolheat_mode",
        "P06 Heizmodus",
        {1: "Heizung", 3: "Heizung und Warmwasser", 0: "Nur Warmwasser"},
    ),
    # Ebenso "Test" (3).
    SelectControl(
        "0x0190", "P07 Modus", {0: "Normal", 1: "Energiesparmodus", 2: "Nacht"}
    ),
)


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
    NumberControl(
        "water_heat_set_temp", "P04 Warmwassersollwert einstellen",
        20, 55, 0.5, "°C", True,
    ),
    NumberControl("0x00C8", "P05 Schaltdifferenz Warmwasser", 2, 10, 1, "K"),
    *(
        NumberControl(
            name, f"E{i:02d} Eco-Außentemperatur {i} einstellen", -25, 20, 1, "°C"
        )
        for i, name in enumerate(ECO_OUTSIDE, 1)
    ),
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
    *(
        NumberControl(
            f"0x{0x0179 + i:04X}", f"E{17 + i} Eco-Warmwassertemperatur {i + 1}",
            20, 55, 0.5, "°C", True,
        )
        for i in range(4)
    ),
    # Normalmodus: R00 bis R03 und R30 bis R33 liegen am Regler hintereinander.
    *(
        NumberControl(
            f"0x{0x00FC + i:04X}", f"R{r:02d} Warmwasserfrequenz {i + 1}",
            30, 110, 1, "Hz",
        )
        for i, r in enumerate((0, 1, 2, 3, 30, 31, 32, 33))
    ),
    *(
        NumberControl(
            f"0x{0x012D + i:04X}", f"R{34 + i} Eco-Warmwasserfrequenz {i + 1}",
            30, 110, 1, "Hz",
        )
        for i in range(8)
    ),
)
