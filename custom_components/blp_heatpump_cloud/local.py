"""Lokale Datenquelle: Home Assistant ist der Server für das WLAN-Modul."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
import contextlib
import logging
import time
from typing import Any

import aiohttp

from .api import CloudClient, CloudError, Device, WriteError
from .definition import active_faults, decode, encode
from .protocol import CONFIG, LIVE_OFF, LIVE_ON, READ_ALL, ModuleParser, Segment

_LOGGER = logging.getLogger(__name__)

LISTEN_PORT = 1886
SERVER = ("m2m.sprsun.com", 1886)
READ_SECONDS = 30
REPORT_TIMEOUT = 25
STALE_SECONDS = 180
WRITE_TRIES = 4
MAX_MISSES = 8
WRITE_RETRY_SECONDS = 5
CONNECT_TIMEOUT = 10
SERVER_RETRY_SECONDS = 60
START_DELAY = 3


class LocalClient(CloudClient):
    """Gleiche Schnittstelle wie CloudClient, aber ohne Konto und Hersteller-API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        identity: dict[str, str],
        forward: bool,
        load_definition: Callable[[str], Awaitable[dict[str, Any]]],
        on_update: Callable[[], None],
        listen: tuple[str, int] | None = None,
        server: tuple[str, int] | None = None,
    ) -> None:
        super().__init__(
            session, "", "", load_definition=load_definition, on_update=on_update
        )
        self._identity = identity
        self.forward = forward
        self._listen = listen or ("0.0.0.0", LISTEN_PORT)
        self.server = server or SERVER
        self._session_task: _Module | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._registers: dict[int, int] = {}
        self._coils: dict[int, int] = {}
        self.log: deque[str] = deque(maxlen=120)

    @property
    def device(self) -> Device:
        return next(iter(self.devices.values()))

    @property
    def available(self) -> bool:
        if not self.connected or not self.devices:
            return False
        last = self.device.last_data
        return last is not None and time.time() - last < STALE_SECONDS

    async def run(self) -> None:
        delay = 5
        while not self.devices:
            try:
                product = self._identity["product_key"]
                definition = await self._load_definition(product)
            except CloudError as err:
                self._note(err)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 300)
                continue
            key = self._identity["key"]
            self.devices[key] = Device(
                key=key,
                mac="",
                product_key=product,
                name=self._identity["name"],
                definition=definition,
            )
        while True:
            try:
                listener = await asyncio.start_server(self._accept, *self._listen)
                break
            except OSError as err:
                self._note(CloudError(f"Port {self._listen[1]} ist belegt: {err}"))
                await asyncio.sleep(30)
        self.last_error = None
        self._on_update()
        try:
            while True:
                await asyncio.sleep(5)
                self._check_pending(self.device)
                self._on_update()
        finally:
            listener.close()
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _accept(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.current_task()
        assert task
        self._tasks.add(task)
        if self._session_task:
            self._session_task.close()
        module = self._session_task = _Module(self, reader, writer)
        self.connected = self.device.online = True
        self.messages["Verbindungen"] += 1
        self._on_update()
        try:
            await module.run()
        except (OSError, asyncio.CancelledError) as err:
            _LOGGER.debug("Modulverbindung beendet: %r", err)
        finally:
            module.close()
            self._tasks.discard(task)
            if self._session_task is module:
                self._session_task = None
                self.connected = self.device.online = False
                self._fail_write("Verbindung zum WLAN-Modul verloren")
            self._on_update()

    def record(self, who: str, data: bytes) -> None:
        shown = "TCP-REG-…" if data.startswith(b"TCP-REG-") else data.hex(" ")
        self.log.append(f"{time.strftime('%H:%M:%S')} {who}: {shown[:120]}")

    def store(self, segment: Segment) -> None:
        coils, values = segment.values()
        (self._coils if coils else self._registers).update(values)
        self.messages["Berichtseinträge"] += 1
        device = self.device
        device.data.update(decode(device.definition, self._registers, self._coils))
        device.last_data = time.time()
        faults = active_faults(device.definition, self._registers)
        if faults is not None:
            device.alarm, device.alarm_attrs = bool(faults), faults
        self._check_pending(device)
        self._on_update()

    async def _write_once(self, device: Device, name: str, value: int | float) -> None:
        module = self._session_task
        if module is None:
            raise WriteError("WLAN-Modul ist nicht verbunden")
        telegram = encode(device.definition, name, value)
        if telegram is None:
            raise WriteError("Einstellung ist lokal nicht schreibbar")
        await module.write(telegram)
        device.pending[name] = (value, time.monotonic())
        self._check_pending(device)
        module.request_soon()


class _Module:
    """Eine Verbindung des WLAN-Moduls, auf Wunsch mit Weiterleitung."""

    def __init__(
        self,
        client: LocalClient,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self.client = client
        self.reader = reader
        self.writer = writer
        self.server: asyncio.StreamWriter | None = None
        self._parser = ModuleParser()
        self._blocks = 8
        self._configured = asyncio.Event()
        self._report = asyncio.Event()
        self._soon = asyncio.Event()
        self._own_read = False
        self._server_read = False
        self._server_live = False
        self._ack: tuple[bytes, asyncio.Future[bool]] | None = None

    def close(self) -> None:
        for writer in (self.writer, self.server):
            if writer:
                writer.close()
        self.server = None

    async def run(self) -> None:
        server_reader = await self._connect() if self.client.forward else None
        pump = asyncio.create_task(self._pump_loop())
        ends = [pump]
        if self.client.forward:
            # Endet, wenn sich das Modul bei der Cloud neu anmelden soll.
            ends.append(asyncio.create_task(self._server_loop(server_reader)))
        tasks = [*ends, asyncio.create_task(self._read_loop())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _connect(self) -> asyncio.StreamReader | None:
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                reader, self.server = await asyncio.open_connection(*self.client.server)
        except (OSError, TimeoutError) as err:
            self.client._note(CloudError(f"App-Cloud nicht erreichbar: {err!r}"))
            return None
        self.client.traffic += 500
        return reader

    async def _send(self, data: bytes) -> None:
        self.client.record("HA", data)
        self.writer.write(data)
        await self.writer.drain()

    # --- Modul -> Home Assistant (-> Cloud) ---

    async def _pump_loop(self) -> None:
        while True:
            try:
                async with asyncio.timeout(2 if self._parser.waiting else None):
                    data = await self.reader.read(4096)
            except TimeoutError:
                segments = self._parser.flush()
            else:
                if not data:
                    return
                segments = self._parser.feed(data)
            onward = b"".join([s.raw for s in segments if await self._segment(s)])
            if onward and self.server:
                self.client.traffic += len(onward) + 80
                with contextlib.suppress(OSError):
                    self.server.write(onward)
                    await self.server.drain()

    async def _segment(self, segment: Segment) -> bool:
        """Auswerten; Rückgabe: an die Cloud weiterleiten?"""
        if segment.kind == "item":
            self.client.store(segment)
            onward = self._server_live or self._server_read or not self._own_read
            if segment.index == self._blocks - 1:
                self._own_read = self._server_read = False
                self._report.set()
            return onward
        self.client.record("Modul", segment.raw)
        if segment.kind == "ack" and self._ack:
            telegram, done = self._ack
            answer = segment.raw[1:]
            if answer == telegram or (
                answer[1] & 0x80 and answer[1] & 0x7F == telegram[1]
            ):
                if not done.done():
                    done.set_result(answer == telegram)
                return False
        elif segment.kind == "config":
            self._blocks = segment.raw[2]
            self._configured.set()
        elif segment.kind == "query":
            if self.server is None:
                await self._send(CONFIG)
        return True

    # --- Cloud -> Modul ---

    async def _server_loop(self, reader: asyncio.StreamReader | None) -> None:
        started = time.monotonic()
        if reader:
            with contextlib.suppress(OSError):
                while data := await reader.read(4096):
                    self.client.traffic += len(data) + 80
                    self.client.record("Cloud", data)
                    if READ_ALL in data:
                        self._server_read = True
                    on, off = data.rfind(LIVE_ON), data.rfind(LIVE_OFF)
                    if on != off:
                        self._server_live = on > off
                    self.writer.write(data)
                    await self.writer.drain()
            if self.server:
                self.server.close()
                self.server = None
            self._server_live = self._server_read = False
            if time.monotonic() - started > SERVER_RETRY_SECONDS:
                return
        # Lokal weiterarbeiten, bis die Cloud wieder erreichbar ist.
        while True:
            await asyncio.sleep(SERVER_RETRY_SECONDS)
            with contextlib.suppress(OSError, TimeoutError):
                async with asyncio.timeout(CONNECT_TIMEOUT):
                    _, probe = await asyncio.open_connection(*self.client.server)
                probe.close()
                return

    # --- eigene Anfragen ---

    def request_soon(self) -> None:
        self._soon.set()

    async def _read_loop(self) -> None:
        await asyncio.sleep(START_DELAY)
        misses = 0
        while True:
            self._report.clear()
            self._soon.clear()
            if misses and (self.server is None or misses >= 3):
                # Nach einem Neustart kennt das Modul seine Abfrageliste nicht.
                await self._send(CONFIG)
                await asyncio.sleep(1)
            self._own_read = True
            await self._send(READ_ALL)
            try:
                async with asyncio.timeout(REPORT_TIMEOUT):
                    await self._report.wait()
                misses = 0
            except TimeoutError:
                self._own_read = False
                misses += 1
                self.client.messages["Berichte ausgeblieben"] += 1
                if misses >= MAX_MISSES:
                    return  # tote Verbindung: das Modul meldet sich neu an
                continue
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(READ_SECONDS):
                    await self._soon.wait()

    async def write(self, telegram: bytes) -> None:
        """Wie die Cloud: Live an, schreiben und bei Bedarf wiederholen."""
        done: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._ack = (telegram, done)
        live = not self._server_live
        try:
            if live:
                await self._send(LIVE_ON)
            for _ in range(WRITE_TRIES):
                await self._send(telegram)
                await asyncio.wait({done}, timeout=WRITE_RETRY_SECONDS)
                if done.done():
                    break
            else:
                raise WriteError("keine Bestätigung der Wärmepumpe")
            if not done.result():
                raise WriteError("von der Wärmepumpe abgelehnt")
        except OSError as err:
            raise WriteError("Verbindung zum WLAN-Modul verloren") from err
        finally:
            self._ack = None
            if live and not self._server_live:
                with contextlib.suppress(OSError):
                    await self._send(LIVE_OFF)
