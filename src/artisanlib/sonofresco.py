#
# ABOUT
# Sonofresco fluid-bed roaster support for artisan scope (read-only)
#
# COPYRIGHT (C) 2010-2026 The artisan team represented by
#   Marko Luther <marko.luther@gmx.net> (maintainer) and all contributors
#
# LICENSE
# This program or module is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SAFETY: this module only ever sends the frames in ALLOWED_OUT and the lowercase profile
# read-backs. Any other frame (profile writes, sensor type, unknown ids) raises ForbiddenFrame
# before it reaches the port.

import os
import re
import sys
import asyncio
import time
import logging
from dataclasses import dataclass, field
from collections.abc import Callable
from typing import Final, override, TYPE_CHECKING

from artisanlib.async_comm import AsyncComm

if TYPE_CHECKING:
    from artisanlib.atypes import SerialSettings # pylint: disable=unused-import

_log: Final[logging.Logger] = logging.getLogger(__name__)

HANDSHAKE: Final[str] = '00'
POLL: Final[str] = '01'
END_TIME_REQUEST: Final[str] = '05'
ALLOWED_OUT: Final[frozenset[str]] = frozenset({HANDSHAKE, POLL, END_TIME_REQUEST})


class ForbiddenFrame(Exception):
    """Raised when something tries to send a frame that is not on the read-only allowlist."""


def is_allowed_out(frame: str) -> bool:
    """Allowed: 00, 01, 05, and lowercase profile read-backs b1..f6, fB..fF (never uppercase)."""
    if frame in ALLOWED_OUT:
        return True
    # segment read-back: slot letter b-f lowercase + segment digit 1-6
    if re.fullmatch(r'[b-f][1-6]', frame):
        return True
    # roast-level read-back: 'f' + slot letter B-F (the only mixed-case frame ADR uses)
    return re.fullmatch(r'f[B-F]', frame) is not None


# --- inbound frames -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Frame:
    kind: str  # 'fw', 'status', 'temp', 'time', 'end_temp', 'end_time', 'profile'
    value: float  # fw: version; status: code; temp/end_temp: degC; time/end_time: seconds
    raw: str
    extra: int | None = None  # status: profile slot


_RES: Final = [
    ('fw', re.compile(r'^00(\d{3})$')),
    ('status', re.compile(r'^01([0-9A-Fa-f]{2})([0-9A-Fa-f])$')),
    ('temp', re.compile(r'^02(\d{3})$')),
    ('time', re.compile(r'^03([0-9A-Fa-f]{2}):([0-9A-Fa-f]{2})$')),
    ('end_temp', re.compile(r'^04([0-9A-Fa-f]{4})$')),
    ('end_time', re.compile(r'^05([0-9A-Fa-f]{2}):([0-9A-Fa-f]{2})$')),
]


def parse_frame(line: str) -> Frame | None:
    """Parse one frame (without the trailing CR). Returns None for anything not a known frame."""
    line = line.strip()
    for kind, rx in _RES:
        m = rx.match(line)
        if not m:
            continue
        g = m.groups()
        if kind == 'fw':
            return Frame(kind, int(g[0]), line)
        if kind == 'status':
            return Frame(kind, int(g[0], 16), line, int(g[1], 16))
        if kind == 'temp':
            return Frame(kind, float(int(g[0])), line)  # whole degC
        if kind in ('time', 'end_time'):
            return Frame(kind, int(g[0], 16) * 60 + int(g[1], 16), line)
        if kind == 'end_temp':
            return Frame(kind, int(g[0], 16) / 10.0, line)  # tenths of degC
    return None


class Parser:
    """Buffers raw bytes/text and yields frames. Splits on CR only; drops noise."""

    def __init__(self) -> None:
        self._buf = ''
        self.dropped = 0

    def feed(self, data: bytes | str) -> list[Frame]:
        if isinstance(data, bytes):
            data = data.decode('ascii', errors='ignore')
        self._buf += re.sub(r'[^\x20-\x7e\r]', '', data)
        parts = self._buf.split('\r')
        self._buf = parts.pop()  # incomplete tail stays buffered
        if len(self._buf) > 256:  # runaway noise without CR
            self._buf = ''
        out: list[Frame] = []
        for p in parts:
            if not p:
                continue
            f = parse_frame(p)
            if f is not None:
                out.append(f)
            elif not re.fullmatch(r'[a-fA-F][0-9a-fA-F]*|[b-f]\d.*', p):
                self.dropped += 1
        return out


# --- roast tracker ------------------------------------------------------------------------------
@dataclass
class Sample:
    t_wall: float
    timer_s: int
    temp_c: float


@dataclass
class RoastTracker:
    """Turns frames into roast events. CHARGE = timer reset (first 03 frame after a gap or a drop of
    the timer). DROP = 04 end-roast frame. Status is NOT used as a roast flag. F* statuses -> alarms.
    The timer keeps running through cooling and then stops: roast over = no 03 for IDLE_GAP s."""

    idle_gap: float = 5.0
    on_charge: Callable[[float], None] | None = None
    on_drop: Callable[[float, float, int], None] | None = None  # wall time, end temp C, timer s
    on_alarm: Callable[[float, int], None] | None = None
    on_sample: Callable[[Sample], None] | None = None

    firmware: int | None = None
    status: int | None = None
    profile_slot: int | None = None
    temp_c: float | None = None
    timer_s: int | None = None
    charge_wall: float | None = None
    drop: tuple[float, float, int] | None = None
    end_time_s: int | None = None
    samples: list[Sample] = field(default_factory=list)
    alarms: list[tuple[float, int]] = field(default_factory=list)
    _last_timer_wall: float | None = None

    def feed(self, f: Frame, now: float) -> None:
        if f.kind == 'fw':
            self.firmware = int(f.value)
        elif f.kind == 'status':
            st = int(f.value)
            if (st & 0xF0) == 0xF0 and st != self.status:
                self.alarms.append((now, st))
                if self.on_alarm:
                    self.on_alarm(now, st)
            self.status, self.profile_slot = st, f.extra
        elif f.kind == 'temp':
            self.temp_c = float(f.value)
        elif f.kind == 'time':
            timer = int(f.value)
            gap = self._last_timer_wall is None or now - self._last_timer_wall > self.idle_gap
            reset = self.timer_s is not None and timer < self.timer_s
            # after a gap the same roast goes on if its timer advanced with the clock
            continued = (self.timer_s is not None and self._last_timer_wall is not None
                         and abs((timer - self.timer_s) - (now - self._last_timer_wall)) <= self.idle_gap)
            if reset or (gap and not continued):
                # A stale timer value (previous roast) can precede the real reset by a second:
                # if the reset follows a gap-start within 3 s, keep the earlier CHARGE time.
                stale_start = (reset and not gap and self.charge_wall is not None
                               and now - self.charge_wall <= 3.0 and len(self.samples) <= 3)
                if not stale_start:
                    self.charge_wall = now
                    if self.on_charge:
                        self.on_charge(now)
                self.drop, self.end_time_s = None, None
                self.samples = []
            self.timer_s, self._last_timer_wall = timer, now
            if self.temp_c is not None:
                smp = Sample(now, timer, self.temp_c)
                self.samples.append(smp)
                if self.on_sample:
                    self.on_sample(smp)
        elif f.kind == 'end_temp':
            if self.charge_wall is not None and self.drop is None:
                self.drop = (now, float(f.value), self.timer_s or 0)
                if self.on_drop:
                    self.on_drop(*self.drop)
        elif f.kind == 'end_time':
            self.end_time_s = int(f.value)

    def temp_at(self, timer_s: int) -> float | None:
        for s in self.samples:
            if s.timer_s == timer_s:
                return s.temp_c
        return None


# --- direct Bluetooth (macOS) -------------------------------------------------------------------
# macOS does not reliably bring the /dev/cu.Roaster-* serial port back up once it has been closed.
# A small helper (tools/sonofresco/sfbluetooth.swift) opens the RFCOMM link itself and passes the
# bytes through stdin/stdout.
HELPER_NAME: Final[str] = 'sfbluetooth'
PORT_PREFIX: Final[str] = '/dev/cu.'


def find_helper() -> str | None:
    if sys.platform != 'darwin':
        return None
    base = getattr(sys, '_MEIPASS', None) or os.path.join(os.path.dirname(__file__), '..', '..', 'tools', 'sonofresco')
    path = os.path.join(base, HELPER_NAME)
    return path if os.access(path, os.X_OK) else None


def bluetooth_name(port: str) -> str | None:
    """Paired device name behind a roaster's serial port, if it can be reached directly."""
    if port.startswith(f'{PORT_PREFIX}Roaster') and find_helper() is not None:
        return port[len(PORT_PREFIX):]
    return None


# --- Artisan device -----------------------------------------------------------------------------
class Sonofresco(AsyncComm):
    """Read-only Sonofresco roaster device on a serial port (the Bluetooth RFCOMM port macOS
    exposes as /dev/cu.Roaster-*). Artisan's sampler calls getBT(). Optional handlers are
    called from the asyncio thread; the caller must marshal them to the GUI thread (signals)."""

    HANDSHAKE_DELAY: Final[float] = 2.0  # s after open, as the vendor app
    POLL_INTERVAL: Final[float] = 2.0
    OFF_GAP: Final[float] = 10.0  # no timer frame this long after a roast = cooling done
    RISE_C: Final[float] = 3.0  # BT rise within RISE_WINDOW that starts recording
    RISE_WINDOW: Final[float] = 60.0
    OPEN_TIMEOUT: Final[float] = 30.0   # opening the RFCOMM channel takes several seconds
    RETRY_DELAY: Final[float] = 3.0     # after a failed open
    SILENCE_LIMIT: float = 10.0         # every poll is answered: longer silence means a dead link

    def __init__(self, serial: 'SerialSettings',
                 connected_handler: Callable[[], None] | None = None,
                 disconnected_handler: Callable[[], None] | None = None,
                 start_handler: Callable[[], None] | None = None,
                 charge_handler: Callable[[], None] | None = None,
                 drop_handler: Callable[[], None] | None = None,
                 off_handler: Callable[[], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__('127.0.0.1', 0, serial, self._on_connected, disconnected_handler)
        self._user_connected_handler = connected_handler
        self._start_handler = start_handler
        self._off_handler = off_handler
        self._clock = clock
        self._parser = Parser()
        self._poll_task: asyncio.Task[None] | None = None
        self._helper: asyncio.subprocess.Process | None = None
        self._helper_log: asyncio.Task[None] | None = None
        self._last_rx = 0.0
        self._connected_at = 0.0
        self._link_lost = False  # link lost during the current roast, no timer frame seen since
        self._roast_active = False  # True from CHARGE until the roaster timer stops
        self._rise_fired = False
        self._recent: list[tuple[float, float]] = []  # (time, BT) for the rise detector
        self._charge_handler = charge_handler
        self._tracker = RoastTracker(
            on_charge=lambda _t: self._on_charge(),
            on_drop=(lambda _t, _temp, _s: drop_handler()) if drop_handler else None,
            on_sample=self._on_sample)

    # external API

    def getBT(self) -> float:
        t = self._tracker.temp_c
        return -1 if t is None else t

    @property
    def roast_active(self) -> bool:
        return self._roast_active

    def getET(self) -> float:  # noqa: PLR6301
        return -1  # the roaster has one thermocouple (air above the bed)

    # sending: only the read-only frames

    def send_frame(self, frame: str) -> None:
        if not is_allowed_out(frame):
            raise ForbiddenFrame(frame)
        self.send(f'{frame}\r'.encode('ascii'))

    @staticmethod
    def _payload_allowed(message: bytes) -> bool:
        """True for the empty shutdown sentinel and for exactly one allowed frame ended by CR."""
        if message == b'':
            return True
        try:
            text = message.decode('ascii')
        except UnicodeDecodeError:
            return False
        return text.endswith('\r') and is_allowed_out(text[:-1])

    @override
    def send(self, message: bytes) -> None:
        if not self._payload_allowed(message):
            raise ForbiddenFrame(message)
        super().send(message)

    @override
    def send_await(self, message: bytes, timeout: float | None = None, serialize: bool = False, delay: float = 0) -> bool:
        if not self._payload_allowed(message):
            raise ForbiddenFrame(message)
        return super().send_await(message, timeout, serialize, delay)

    @override
    async def write(self, writer: asyncio.StreamWriter, message: bytes) -> None:
        # last line of defense, at the single place where bytes reach the port
        if not self._payload_allowed(message):
            _log.error('refused to write forbidden frame %r', message)
            return
        await super().write(writer, message)

    # asyncio side

    @override
    async def connect(self, connect_timeout: float = 5) -> None:
        await super().connect(max(connect_timeout, self.OPEN_TIMEOUT))

    @override
    async def open_serial_connection(self, url: str, **kwargs: int | float | str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]: # type: ignore[override] # pylint: disable=arguments-differ
        self._helper = None
        name = bluetooth_name(url)
        helper = find_helper()
        if name is None or helper is None:
            return await AsyncComm.open_serial_connection(url, **kwargs) # type: ignore[arg-type]
        try:
            process = await asyncio.create_subprocess_exec(helper, name,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except OSError:  # e.g. built for another architecture
            _log.exception('cannot run %s: using the serial port', helper)
            return await AsyncComm.open_serial_connection(url, **kwargs) # type: ignore[arg-type]
        assert process.stdin is not None and process.stdout is not None and process.stderr is not None
        self._helper_log = asyncio.create_task(self._log_helper(process.stderr))
        try:
            await process.stdout.readuntil(b'\r') # '#ready' once the link is open
        except asyncio.IncompleteReadError as e:
            await asyncio.sleep(self.RETRY_DELAY)
            raise ConnectionError(f'no Bluetooth link to {name}') from e
        except asyncio.CancelledError:
            process.terminate()
            raise
        self._helper = process
        return process.stdout, process.stdin

    @staticmethod
    async def _log_helper(stream: asyncio.StreamReader) -> None:
        while line := await stream.readline():
            _log.info('sfbluetooth: %s', line.decode('utf-8', 'replace').rstrip())

    def _on_connected(self) -> None:
        self._last_rx = self._connected_at = self._clock()
        self._poll_task = asyncio.get_running_loop().create_task(self._poll())
        if self._user_connected_handler is not None:
            self._user_connected_handler()

    async def _poll(self) -> None:
        await asyncio.sleep(self.HANDSHAKE_DELAY)
        self.send_frame(HANDSHAKE)
        while True:
            await asyncio.sleep(self.POLL_INTERVAL)
            self.send_frame(POLL)
            self._check_idle()
            if (self._helper is not None and self._helper.returncode is None
                    and self._clock() - self._last_rx > self.SILENCE_LIMIT):
                _log.info('no data for %ss: reconnecting', self.SILENCE_LIMIT)
                self._helper.terminate()

    @override
    def reset_readings(self) -> None:
        if self._poll_task is not None:
            self._poll_task.cancel()
            self._poll_task = None
        self._parser = Parser()
        self._tracker.temp_c = None  # no stale temperature while the link is down
        # A lost link does not end the roast: the roast state is kept, so the reconnected link goes on
        # with the same recording. An intentional stop discards this object.
        if self._roast_active:
            self._link_lost = True
        else:
            self._rise_fired = False
            self._recent = []

    @override
    async def read_msg(self, stream: asyncio.StreamReader) -> None:
        self.handle_data(await stream.read(4096))

    def handle_data(self, data: bytes) -> None:
        now = self._clock()
        if data:
            self._last_rx = now
        for frame in self._parser.feed(data):
            self._tracker.feed(frame, now)
            if frame.kind == 'time':
                self._link_lost = False
            if frame.kind == 'temp' and not self._rise_fired:
                self._feed_rise(now, frame.value)  # START can precede the first timer frame
            if frame.kind == 'end_temp':
                self.send_frame(END_TIME_REQUEST)

    # roast events

    def _on_sample(self, smp: Sample) -> None:
        if not self._rise_fired:  # timer-based fallback for the rise detector
            self._feed_rise(smp.t_wall, smp.temp_c)

    def _feed_rise(self, now: float, temp_c: float) -> None:
        # start recording when BT starts to rise (once per roast; re-armed by the next timer reset)
        self._recent = [(w, t) for (w, t) in self._recent if now - w <= self.RISE_WINDOW]
        self._recent.append((now, temp_c))
        if (not self._rise_fired and self._start_handler is not None
                and temp_c - min(t for _w, t in self._recent) >= self.RISE_C):
            self._rise_fired = True
            self._start_handler()

    def _on_charge(self) -> None:
        # roaster timer reset = roast start. The charge handler (GUI side) starts the recording
        # if it does not run yet, then marks CHARGE.
        if self._link_lost and self._roast_active and self._off_handler is not None:
            self._off_handler()  # that roast ended while the link was down: end its recording first
        self._rise_fired = True  # no START from the rise detector in this roast
        self._roast_active = True
        self._recent = []
        if self._charge_handler is not None:
            self._charge_handler()

    def _check_idle(self) -> None:
        # the roaster timer runs through cooling and then stops: that ends the recording (once per roast)
        last = self._tracker._last_timer_wall  # pylint: disable=protected-access
        # Judged by what arrived, not by the clock: the roaster keeps answering polls after its timer
        # stops, so silence means a dead link. After a reconnect the gap counts from the reconnect.
        if self._roast_active and last is not None and self._last_rx - max(last, self._connected_at) > self.OFF_GAP:
            self._roast_active = False
            self._rise_fired = False
            self._recent = []
            if self._off_handler is not None:
                self._off_handler()
