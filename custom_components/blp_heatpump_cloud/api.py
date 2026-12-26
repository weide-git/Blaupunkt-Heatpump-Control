"""Client für die Hersteller-Cloud, nachgebildet nach der App."""

from __future__ import annotations

import asyncio
from collections import Counter, deque
from collections.abc import Awaitable, Callable
import contextlib
from dataclasses import dataclass, field
import hashlib
import json
import logging
import time
from typing import Any

import aiohttp

from .const import APP_KEY, APP_SECRET, HTTP_BASE, WS_URL

_LOGGER = logging.getLogger(__name__)

SUCCESS = "sis.sdk.Success"
TOKEN_ERRORS = ("sis.api.InvalidToken", "sis.api.NotExistToken")
PING_SECONDS = 15
SILENCE_SECONDS = 90
RESUBSCRIBE_SECONDS = 300
KICKED_PAUSE = 600
MAX_BACKOFF = 300
WRITE_TIMEOUT = 30
PENDING_SECONDS = 300
PENDING_REREAD_SECONDS = 30
# Abfrage im Intervall: auf die zweite Meldung warten, denn die erste kann ein
# älterer, in der Cloud zwischengespeicherter Stand sein.
CYCLE_PUSHES = 2
CYCLE_SECONDS = 25
CYCLE_FAIL_SECONDS = 60
# Grobe Zuschläge für das geschätzte Datenvolumen (TCP/TLS).
MESSAGE_OVERHEAD = 150
CONNECT_OVERHEAD = 7000


class CloudError(Exception):
    """Cloud nicht erreichbar oder unerwartete Antwort."""


class AuthError(CloudError):
    """Anmeldung abgelehnt."""


class CertificateError(CloudError):
    """Zertifikat des Datenservers ungültig."""


class TokenError(CloudError):
    """Sitzung ungültig, zum Beispiel durch eine andere Anmeldung."""


class WriteError(CloudError):
    """Einstellung nicht übernommen oder nicht bestätigt."""


@dataclass
class Device:
    key: str
    mac: str
    product_key: str
    name: str
    definition: dict[str, Any]
    online: bool = False
    alarm: bool | None = None
    alarm_attrs: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    last_data: float | None = None
    # Angenommene, aber noch nicht zurückgemeldete Werte: (Wert, Zeitpunkt)
    pending: dict[str, tuple[int | float, float]] = field(default_factory=dict)

    def setting(self, name: str) -> Any:
        """Eingestellter Wert; ein ausstehender hat Vorrang vor dem alten."""
        return self.pending[name][0] if name in self.pending else self.data.get(name)


@dataclass
class _Write:
    """Laufender Schreibvorgang."""

    device: Device
    name: str
    value: int | float
    done: asyncio.Future[None]


class CloudClient:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        verify_ws: bool = True,
        load_definition: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
        on_update: Callable[[], None] = lambda: None,
        on_auth_failed: Callable[[], None] = lambda: None,
        poll_seconds: Callable[[], int] = lambda: 0,
        http_base: str = HTTP_BASE,
        ws_url: str = WS_URL,
    ) -> None:
        self._session = session
        self._username = username
        # Die App überträgt das Passwort als MD5-Hash.
        self._password = hashlib.md5(password.encode()).hexdigest()
        self._ssl = True if verify_ws else False
        self._load_definition = load_definition or self.fetch_definition
        self._on_update = on_update
        self._on_auth_failed = on_auth_failed
        self._poll_seconds = poll_seconds
        self._wake = asyncio.Event()
        self._writers = 0
        self._pushes: Counter[str] = Counter()
        self._closing = False
        self._last_cycle: float | None = None
        self.traffic = 0
        self._http = http_base
        self._ws_url = ws_url
        self._uid: Any = None
        self._token: str | None = None
        self._login_time = 0.0
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._subscribed: dict[str, float] = {}
        self.connected = False
        self.last_error: str | None = None
        self.messages: Counter[str] = Counter()
        self.devices: dict[str, Device] = {}
        self._write_lock = asyncio.Lock()
        self._write: _Write | None = None
        self.writes: deque[str] = deque(maxlen=20)

    @property
    def available(self) -> bool:
        """Verbunden oder im Intervallbetrieb vor kurzem erfolgreich abgefragt."""
        if self.connected:
            return True
        poll = self._poll_seconds()
        if not poll or self._last_cycle is None:
            return False
        return time.monotonic() - self._last_cycle < max(3 * poll, 900)

    async def login(self) -> None:
        try:
            async with asyncio.timeout(20):
                response = await self._session.post(
                    f"{self._http}/JCloud/user/login",
                    json={"username": self._username, "password": self._password},
                    headers={"ApplicationKey": APP_KEY},
                )
                async with response:
                    if response.status >= 500:
                        raise CloudError(f"Login: HTTP {response.status}")
                    body = await response.json(content_type=None)
                    self.traffic += CONNECT_OVERHEAD
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CloudError(f"Login nicht möglich: {type(err).__name__}") from err
        if not isinstance(body, dict):
            raise CloudError("Login: unerwartete Antwort")
        data = body.get("data")
        if str(body.get("code")) != "200" or not isinstance(data, dict):
            raise AuthError(f"Login abgelehnt: {body.get('result_code')}")
        if not data.get("token"):
            raise CloudError("Login: Antwort ohne Token")
        self._uid, self._token = data.get("uid"), data["token"]
        self._login_time = time.monotonic()

    async def fetch_definition(self, product_key: str) -> dict[str, Any]:
        """Öffentliche Gerätebeschreibung: Namen, Einheiten und Typen der Werte."""
        if not product_key.isalnum():
            raise CloudError("Ungültiger Produktschlüssel")
        url = f"{self._http}/pk_json/{product_key}/{product_key}.json"
        try:
            async with asyncio.timeout(30), self._session.get(url) as response:
                response.raise_for_status()
                raw = await response.read()
                self.traffic += len(raw) + CONNECT_OVERHEAD
                body = json.loads(raw)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CloudError(f"Gerätebeschreibung: {type(err).__name__}") from err
        if not isinstance(body, dict) or "addrs" not in body:
            raise CloudError("Gerätebeschreibung: unerwartete Antwort")
        return body

    async def test(self) -> int:
        """Für die Einrichtung: anmelden und Geräteliste abrufen."""
        await self.login()
        listed: asyncio.Future[int] = asyncio.get_running_loop().create_future()

        def update() -> None:
            if self._listed and not listed.done():
                listed.set_result(len(self.devices))

        self._listed = False
        self._on_update = update
        task = asyncio.create_task(self._connection())
        try:
            async with asyncio.timeout(45):
                await asyncio.wait({task, listed}, return_when=asyncio.FIRST_COMPLETED)
        except TimeoutError as err:
            raise CloudError("Keine Geräteliste erhalten") from err
        finally:
            task.cancel()
            result = (await asyncio.gather(task, return_exceptions=True))[0]
        if listed.done():
            return listed.result()
        if isinstance(result, CloudError):
            raise result
        raise CloudError("Verbindung beendet")

    _listed = False

    async def run(self) -> None:
        """Dauerverbindung mit Wiederanmeldung; endet nur durch Abbruch."""
        delay = 5
        rejected = 0
        while True:
            started = time.monotonic()
            pause: float
            try:
                if self._token is None:
                    await self.login()
                    rejected = 0
                await self._connection()
                # Kehrt nur nach einer vollständigen Abfrage im Intervall zurück.
                delay = 5
                await self._pause(self._poll_seconds())
                continue
            except AuthError as err:
                rejected += 1
                self._note(err)
                if rejected >= 3:
                    self._on_auth_failed()
                    return
                pause = 60
            except TokenError as err:
                self._token = None
                self._note(err)
                # Kurz nach der Anmeldung verdrängt: der App nicht dazwischenfunken.
                recent = time.monotonic() - self._login_time < KICKED_PAUSE
                pause = KICKED_PAUSE if recent else 1
            except CloudError as err:
                self._note(err)
                pause = delay
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unerwarteter Fehler")
                self.last_error = type(err).__name__
                pause = MAX_BACKOFF
            if time.monotonic() - started > MAX_BACKOFF:
                delay = 5
            else:
                delay = min(delay * 2, MAX_BACKOFF)
            self._on_update()
            await self._pause(pause)

    def wake(self) -> None:
        """Laufende Pause beenden, damit ein neues Intervall sofort gilt."""
        self._wake.set()

    async def _pause(self, seconds: float) -> None:
        """Warten; ein Schreibvorgang beendet die Pause sofort."""
        if not self._writers:
            self._wake.clear()
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                await self._wake.wait()

    async def _cycle(self) -> None:
        """Im Intervallbetrieb nach der Abfrage abmelden und trennen."""
        started = time.monotonic()
        while True:
            await asyncio.sleep(0.5)
            if not self._poll_seconds():
                started = time.monotonic()
                continue
            age = time.monotonic() - started
            online = [d for d in self.devices.values() if d.online]
            fewest = min((self._pushes[d.key] for d in online), default=CYCLE_PUSHES)
            ready = self._listed and (
                fewest >= CYCLE_PUSHES or (fewest and age > CYCLE_SECONDS)
            )
            busy = self._writers or any(d.pending for d in self.devices.values())
            if busy or not (ready or age > CYCLE_FAIL_SECONDS):
                continue
            self._closing = True
            if ready:
                with contextlib.suppress(CloudError):
                    for device in online:
                        await self._subscribe(device, False)
                self._last_cycle = time.monotonic()
            if self._ws:
                await self._ws.close()
            return

    def _note(self, err: Exception) -> None:
        if str(err) != self.last_error:
            _LOGGER.warning("BLP-Cloud: %s", err)
        self.last_error = str(err)

    async def _connection(self) -> None:
        try:
            async with asyncio.timeout(30):
                ws = await self._session.ws_connect(self._ws_url, ssl=self._ssl)
        except aiohttp.ClientConnectorCertificateError as err:
            raise CertificateError("Zertifikat des Datenservers ungültig") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CloudError(f"Datenserver: {type(err).__name__}") from err
        self._ws = ws
        self.traffic += CONNECT_OVERHEAD
        self._subscribed.clear()
        self._pushes.clear()
        self._listed = self._closing = False
        cycle_before = self._last_cycle
        helpers = [
            asyncio.create_task(self._keepalive()),
            asyncio.create_task(self._cycle()),
        ]
        try:
            await self._send(
                {
                    "cmd": "Authenticate",
                    "sn": 1,
                    "app_info": {"app_key": APP_KEY, "app_secret": APP_SECRET},
                    "user_info": {"uid": self._uid, "token": self._token},
                    "log_clear": False,
                    "lan_disable": False,
                    "diff_report": False,
                    "targeting_push": True,
                    "no_devStatus_after_DevList": True,
                }
            )
            while True:
                try:
                    async with asyncio.timeout(SILENCE_SECONDS):
                        message = await ws.receive()
                except TimeoutError as err:
                    raise CloudError("Datenserver antwortet nicht mehr") from err
                if message.type not in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                    if self._closing and self._last_cycle != cycle_before:
                        return
                    raise CloudError("Verbindung vom Datenserver beendet")
                self.traffic += len(message.data) + MESSAGE_OVERHEAD
                try:
                    content = json.loads(message.data)
                except ValueError:
                    continue
                if isinstance(content, dict):
                    await self._handle(content)
        except aiohttp.ClientError as err:
            raise CloudError(f"Datenserver: {type(err).__name__}") from err
        finally:
            for helper in helpers:
                helper.cancel()
            await asyncio.gather(*helpers, return_exceptions=True)
            self._ws = None
            self.connected = False
            self._fail_write("Verbindung während des Schreibens verloren")
            with contextlib.suppress(Exception):
                async with asyncio.timeout(5):
                    await ws.close()
            self._on_update()

    async def _send(self, message: dict[str, Any]) -> None:
        if self._ws is None or self._ws.closed:
            raise CloudError("Nicht verbunden")
        try:
            text = json.dumps(message)
            self.traffic += len(text) + MESSAGE_OVERHEAD
            await self._ws.send_str(text)
        except (aiohttp.ClientError, ConnectionError) as err:
            raise CloudError("Senden fehlgeschlagen") from err

    async def _subscribe(self, device: Device, status: bool = True) -> None:
        self._subscribed[device.key] = time.monotonic()
        await self._send(
            {
                "cmd": "DevicePushOnOff",
                "sn": 1,
                "device_mac": device.mac,
                "device_key": device.key,
                "product_key": device.product_key,
                "status": status,
            }
        )

    async def write(self, device: Device, name: str, value: int | float) -> None:
        """Einen Wert setzen und auf die Bestätigung der Wärmepumpe warten.

        Die Cloud liefert den neuen Wert oft erst nach einer Minute. Bis dahin
        gilt er als ausstehend und wird im Hintergrund geprüft.
        """
        self._writers += 1
        self._wake.set()
        try:
            async with self._write_lock:
                old = device.data.get(name)
                try:
                    await self._ensure_connected(device)
                    await self._write_once(device, name, value)
                except WriteError as err:
                    self._log_write(f"{name}: {old} -> {value} FEHLER: {err}")
                    _LOGGER.warning("Schreiben von %s = %s: %s", name, value, err)
                    raise
                self._log_write(f"{name}: {old} -> {value} angenommen")
        finally:
            self._writers -= 1

    async def _ensure_connected(self, device: Device) -> None:
        """Im Intervallbetrieb für das Schreiben eine Verbindung aufbauen."""
        if not self._poll_seconds():
            return
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(WRITE_TIMEOUT):
                while (
                    not self.connected
                    or self._closing
                    or device.key not in self._subscribed
                ):
                    await asyncio.sleep(0.1)

    def _check_pending(self, device: Device) -> None:
        now = time.monotonic()
        for name, (value, since) in list(device.pending.items()):
            seconds = round(now - since)
            if same_value(device.data.get(name), value):
                self._log_write(f"{name} = {value} zurückgemeldet nach {seconds} s")
            elif seconds >= PENDING_SECONDS:
                self._log_write(f"{name} = {value} FEHLER: nicht zurückgemeldet")
                _LOGGER.warning(
                    "%s = %s wurde angenommen, aber nach %s s meldet die Wärmepumpe %s",
                    name, value, seconds, device.data.get(name),
                )
            else:
                continue
            del device.pending[name]
            self._on_update()

    def _log_write(self, text: str) -> None:
        self.writes.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}")

    async def _write_once(self, device: Device, name: str, value: int | float) -> None:
        if not self.connected or self._closing or not device.online:
            raise WriteError("Wärmepumpe ist nicht verbunden")
        done: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._write = _Write(device, name, value, done)
        try:
            await self._send(
                {
                    "cmd": "DeviceSendCommand",
                    "sn": 1,
                    "device_mac": device.mac,
                    "device_key": device.key,
                    "product_key": device.product_key,
                    "command": {name: value},
                }
            )
            async with asyncio.timeout(WRITE_TIMEOUT):
                await done
        except TimeoutError as err:
            raise WriteError("keine Bestätigung der Wärmepumpe") from err
        except WriteError:
            raise
        except CloudError as err:
            raise WriteError(str(err)) from err
        finally:
            self._write = None
            if done.done() and not done.cancelled():
                done.exception()

    def _fail_write(self, reason: str) -> None:
        if self._write and not self._write.done.done():
            self._write.done.set_exception(WriteError(reason))

    async def _write_ack(self, cmd: str, code: Any) -> None:
        if self._write is None:
            return
        if code != SUCCESS:
            self._fail_write(f"abgelehnt ({code})")
        elif cmd == "DeviceReportCommandAck":
            write = self._write
            write.device.pending[write.name] = (write.value, time.monotonic())
            if not write.done.done():
                write.done.set_result(None)
            # Wie die App: nach der Bestätigung die Werte neu anfordern.
            await self._subscribe(write.device)

    async def _keepalive(self) -> None:
        while True:
            await asyncio.sleep(PING_SECONDS)
            with contextlib.suppress(CloudError):
                await self._send({"cmd": "Ping", "sn": 1})
                now = time.monotonic()
                for device in list(self.devices.values()):
                    self._check_pending(device)
                    last = self._subscribed.get(device.key)
                    limit = (
                        PENDING_REREAD_SECONDS
                        if device.pending
                        else RESUBSCRIBE_SECONDS
                    )
                    if last is not None and now - last > limit:
                        await self._subscribe(device)

    async def _handle(self, message: dict[str, Any]) -> None:
        cmd = str(message.get("cmd"))
        self.messages[cmd] += 1
        code = message.get("result_code")
        if code in TOKEN_ERRORS or message.get("event_key") in TOKEN_ERRORS:
            raise TokenError("Sitzung ungültig (eventuell durch Anmeldung in der App)")
        if cmd == "AuthenticateAck":
            if code != SUCCESS:
                raise CloudError(f"Datenserver lehnt ab: {code}")
            self.connected = True
            self.last_error = None
        elif cmd == "PushDevicesPublish":
            await self._device_list(message.get("devices") or [])
            self._listed = True
        elif cmd in ("DeviceSendCommandAck", "DeviceReportCommandAck"):
            await self._write_ack(cmd, code)
        elif device := self.devices.get(str(message.get("device_key"))):
            if cmd == "PushDeviceNetStatus":
                await self._net_status(device, message)
            elif cmd == "PushDeviceAttrStatus":
                self._attributes(device, message)
        self._on_update()

    async def _device_list(self, items: list[dict[str, Any]]) -> None:
        for item in items:
            key = str(item["device_key"])
            product = str(item["product_key"])
            device = self.devices.get(key)
            if device is None:
                device = self.devices[key] = Device(
                    key=key,
                    mac=str(item.get("device_mac", "")),
                    product_key=product,
                    name=item.get("device_name") or "BLP Wärmepumpe",
                    definition=await self._load_definition(product),
                )
            device.online = _number(item.get("device_net_status"), 1) != 0
            if device.online:
                await self._subscribe(device)

    async def _net_status(self, device: Device, message: dict[str, Any]) -> None:
        was_online = device.online
        # Gleiche Bedingung wie auf der Detailseite der App.
        device.online = (
            _number(message.get("device_net_status"), 0) != 0
            and _number(message.get("comm_status"), 1) == 1
        )
        if device.online and not was_online:
            await self._subscribe(device)

    def _attributes(self, device: Device, message: dict[str, Any]) -> None:
        status = message.get("attr_status") or {}
        data = status.get("data") or {}
        if not isinstance(data, dict):
            return
        device.data.update(data)
        self._check_pending(device)
        device.online = True
        device.last_data = time.time()
        self._pushes[device.key] += 1
        self._subscribed[device.key] = time.monotonic()
        if "alarm_status" in message:
            device.alarm = _number(message["alarm_status"], 0) == 1
            trigger = (status.get("busi") or {}).get("trigger_show") or {}
            device.alarm_attrs = list(trigger) if device.alarm else []


def _number(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def same_value(reported: Any, written: int | float) -> bool:
    """Vergleicht auch Wahrheitswerte und Zahlen als Text."""
    if isinstance(reported, str) and reported.lower() in ("true", "false"):
        reported = reported.lower() == "true"
    try:
        return abs(float(reported) - float(written)) < 0.01
    except (TypeError, ValueError):
        return False
