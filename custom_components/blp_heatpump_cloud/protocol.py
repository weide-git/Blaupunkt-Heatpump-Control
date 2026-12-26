"""Protokoll zwischen WLAN-Modul (SPRSUN-Firmware) und Server.

Das Modul fragt die Wärmepumpe selbst per Modbus ab. Der Server gibt ihm die
Liste der Blöcke, fordert Berichte an und schickt Schreibtelegramme. Berichte
bestehen aus Einträgen: Nummer, Modbus-Anfrage, Modbus-Antwort.
"""

from __future__ import annotations

from dataclasses import dataclass
import re


def crc16(data: bytes) -> bytes:
    """CRC16/Modbus, niederwertiges Byte zuerst."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc.to_bytes(2, "little")


def frame(*body: int) -> bytes:
    data = bytes(body)
    return data + crc16(data)


# Funktion, Startadresse, Anzahl: so vorgegeben von der Hersteller-Cloud.
BLOCKS = (
    (1, 0x0320, 0x33),
    (3, 0x0001, 0x0D),
    (3, 0x000E, 0x24),
    (3, 0x0032, 0x6E),
    (3, 0x00A0, 0x70),
    (3, 0x0110, 0x70),
    (3, 0x0180, 0x56),
    (3, 0x01F2, 0x37),
)
CONFIG = frame(
    1, 0xF4, len(BLOCKS), *(v for f, a, n in BLOCKS for v in (f, a >> 8, a & 255, n))
)
CONFIG_QUERY = frame(1, 0xF4, 0, 0, 1)
READ_ALL = frame(1, 3, 0, 0, 0, 0)
LIVE_ON = frame(1, 0xF6, 0, 0, 0, 1)
LIVE_OFF = frame(1, 0xF6, 0, 0, 0, 0)


def write_register(address: int, value: int) -> bytes:
    value &= 0xFFFF
    return frame(1, 6, address >> 8, address & 255, value >> 8, value & 255)


def write_coil(address: int, on: bool) -> bytes:
    return frame(1, 5, address >> 8, address & 255, 0xFF if on else 0, 0)


def valid(data: bytes) -> bool:
    return len(data) > 3 and crc16(data[:-2]) == data[-2:]


@dataclass(frozen=True)
class Segment:
    """kind: text, query, config, item, ack oder other."""

    kind: str
    raw: bytes
    index: int = -1

    def values(self) -> tuple[bool, dict[int, int]]:
        """Inhalt eines Berichtseintrags: (sind es Schaltbits?, Adresse -> Wert)."""
        request, data = self.raw[1:9], self.raw[12:-2]
        start = int.from_bytes(request[2:4], "big")
        count = int.from_bytes(request[4:6], "big")
        if request[1] in (1, 2):
            return True, {
                start + i: data[i // 8] >> (i % 8) & 1
                for i in range(min(count, len(data) * 8))
            }
        return False, {
            start + i: int.from_bytes(data[2 * i : 2 * i + 2], "big")
            for i in range(min(count, len(data) // 2))
        }


_TEXT = re.compile(rb"TCP-PING|TCP-REG-(?:(?!TCP-)[ -~])*")


class ModuleParser:
    """Zerlegt den Datenstrom des Moduls verlustfrei in Abschnitte."""

    def __init__(self) -> None:
        self._buf = bytearray()

    @property
    def waiting(self) -> bool:
        return bool(self._buf)

    def feed(self, data: bytes) -> list[Segment]:
        self._buf += data
        result: list[Segment] = []
        junk = bytearray()
        while self._buf:
            found = self._next(bytes(self._buf))
            if found is None:
                break
            if found.kind == "other":
                junk += found.raw
            else:
                if junk:
                    result.append(Segment("other", bytes(junk)))
                    junk.clear()
                result.append(found)
            del self._buf[: len(found.raw)]
        if junk:
            result.append(Segment("other", bytes(junk)))
        return result

    def flush(self) -> list[Segment]:
        """Unvollständigen Rest aufgeben, damit nichts hängen bleibt."""
        if not self._buf:
            return []
        first, rest = bytes(self._buf[:1]), bytes(self._buf[1:])
        self._buf.clear()
        return _merge([Segment("other", first), *self.feed(rest), *self.flush()])

    @staticmethod
    def _next(buf: bytes) -> Segment | None:
        """Nächster Abschnitt; None = braucht mehr Daten."""
        if match := _TEXT.match(buf):
            return Segment("text", match.group())
        if len(buf) < 8 and b"TCP-PING".startswith(buf[:8]):
            return None
        if len(buf) < 8 and b"TCP-REG-".startswith(buf[:8]):
            return None
        if buf[0] == 0xFF:
            if len(buf) < 3:
                return None
            size = 6 if buf[2] & 0x80 else 9
            if len(buf) < size:
                return None
            if valid(buf[1:size]):
                return Segment("ack", buf[:size])
        elif buf[:1] == b"\x01" and (len(buf) < 2 or buf[1] == 0xF4):
            if len(buf) < 7:
                return None
            if buf[:7] == CONFIG_QUERY:
                return Segment("query", buf[:7])
            size = 5 + 4 * buf[2]
            if buf[2] <= 32:
                if len(buf) < size:
                    return None
                if valid(buf[:size]):
                    return Segment("config", buf[:size])
        if buf[0] < 32:
            if len(buf) < 9:
                # Zweites Byte ist die Modbus-Adresse, drittes die Funktion.
                if len(buf) < 3 or (buf[1] == 1 and buf[2] in (1, 2, 3, 4)):
                    return None
            elif buf[2] in (1, 2, 3, 4) and valid(buf[1:9]):
                if len(buf) < 12:
                    return None
                size = 14 if buf[10] & 0x80 else 14 + buf[11]
                if len(buf) < size:
                    return None
                if valid(buf[9:size]):
                    kind = "other" if buf[10] & 0x80 else "item"
                    return Segment(kind, buf[:size], buf[0])
        return Segment("other", buf[:1])


def _merge(segments: list[Segment]) -> list[Segment]:
    result: list[Segment] = []
    for segment in segments:
        if segment.kind == "other" and result and result[-1].kind == "other":
            result[-1] = Segment("other", result[-1].raw + segment.raw)
        else:
            result.append(segment)
    return result
