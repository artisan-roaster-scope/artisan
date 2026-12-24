"""Unit tests for artisanlib.sonofresco: frame parsing, roast tracking and the read-only guard.

The replay tests feed frames recorded from two real Sonofresco roasters (12oz and 1kg, one
simultaneous roast, 2026-12-14) through the parser and tracker. No hardware is needed.
Each line of the data files is `<epoch seconds> <I|O> <payload>`: I = roaster to host, O = host to roaster.
"""

from collections.abc import Callable
from pathlib import Path

import asyncio
import shutil
import subprocess
import sys
from typing import Any
import pytest

from artisanlib.sonofresco import (
    ForbiddenFrame, Parser, RoastTracker, Sonofresco, is_allowed_out, parse_frame)

DATA = Path(__file__).parent / 'data'


def replay(name: str) -> tuple[RoastTracker, list[str]]:
    parser, tracker, sent = Parser(), RoastTracker(), []
    for line in (DATA / name).read_text(encoding='ascii').splitlines():
        t, direction, payload = line.split(' ', 2)
        payload = payload.replace('\\r', '\r')
        if direction == 'O':
            sent.append(payload.rstrip('\r'))
        else:
            for frame in parser.feed(payload):
                tracker.feed(frame, float(t))
    return tracker, sent


def test_replay_12oz() -> None:
    tracker, _ = replay('sonofresco_12oz.txt')
    assert tracker.firmware == 101
    assert tracker.drop is not None
    assert tracker.drop[1] == pytest.approx(186.9)  # 04074D, tenths of degC
    assert tracker.end_time_s == 8 * 60 + 17
    assert tracker.temp_at(300) == 162
    assert tracker.timer_s == 13 * 60 + 16
    assert max(s.temp_c for s in tracker.samples) == 187


def test_replay_1kg() -> None:
    tracker, _ = replay('sonofresco_1kg.txt')
    assert tracker.drop is not None
    assert tracker.drop[1] == pytest.approx(186.4)
    assert tracker.end_time_s == 8 * 60 + 20
    assert tracker.temp_at(300) == 161
    assert tracker.timer_s == 14 * 60 + 3
    assert any(status == 0xF2 for _, status in tracker.alarms)  # failed ignition


@pytest.mark.parametrize('name', ['sonofresco_12oz.txt', 'sonofresco_1kg.txt'])
def test_vendor_app_sent_only_allowed_frames(name: str) -> None:
    _, sent = replay(name)
    assert [f for f in sent if not is_allowed_out(f)] == []


def test_split_frames_and_noise() -> None:
    parser = Parser()
    frames = parser.feed('B0') + parser.feed('\r') + parser.feed('9\r00:04\r\x00\xff0308:3') + parser.feed('2\r02187\r')
    assert [f.raw for f in frames] == ['0308:32', '02187']
    assert parse_frame('c10398') is None


@pytest.mark.parametrize('frame', ['B0', 'F6', 'FB', '07', '0701', '10', '02', '03', '04', 'zz', ''])
def test_forbidden_frames(frame: str) -> None:
    assert not is_allowed_out(frame)


@pytest.mark.parametrize('frame', ['00', '01', '05', 'b1', 'f6', 'fB', 'fF'])
def test_allowed_frames(frame: str) -> None:
    assert is_allowed_out(frame)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_device(events: list[str], clock: FakeClock) -> tuple[Sonofresco, list[bytes]]:
    serial = {'port': '/dev/null', 'baudrate': 9600, 'bytesize': 8, 'stopbits': 1,
              'parity': 'N', 'timeout': 1.0, 'clear_HUPCL': False}
    dev = Sonofresco(serial, start_handler=lambda: events.append('start'),  # type: ignore[arg-type]
                     charge_handler=lambda: events.append('charge'),
                     drop_handler=lambda: events.append('drop'),
                     off_handler=lambda: events.append('off'), clock=clock)
    written: list[bytes] = []
    dev.send = written.append  # type: ignore[method-assign,assignment]
    return dev, written


def test_device_roast_cycle() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, written = make_device(events, clock)
    assert dev.getBT() == -1
    dev.handle_data(b'02050\r0300:00\r')  # timer reset: CHARGE (the GUI side starts recording if needed)
    assert events == ['charge']
    assert dev.roast_active
    assert dev.getBT() == 50
    clock.now += 1
    dev.handle_data(b'02052\r0300:01\r')
    dev.handle_data(b'040748\r')  # end-roast frame
    assert events == ['charge', 'drop']
    assert written == [b'05\r']  # asks for the end-roast time, nothing else
    clock.now += dev.OFF_GAP + 1  # timer stopped: cooling done
    dev.handle_data(b'01001\r')  # the roaster still answers polls
    dev._check_idle()  # pylint: disable=protected-access
    assert events[-1] == 'off'


def test_device_refuses_forbidden_frame() -> None:
    dev, written = make_device([], FakeClock())
    with pytest.raises(ForbiddenFrame):
        dev.send_frame('B0')
    assert written == []


def test_start_on_bt_rise_before_first_timer_frame() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    for temp in (30, 31, 32, 34):  # temperature frames only, no timer yet
        clock.now += 1
        dev.handle_data(f'02{temp:03d}\r'.encode())
    assert events == ['start']
    dev.handle_data(b'0300:00\r')  # timer reset after START: CHARGE, no second START
    assert events == ['start', 'charge']


def test_raw_send_paths_refuse_forbidden_frames() -> None:
    serial = {'port': '/dev/null', 'baudrate': 9600, 'bytesize': 8, 'stopbits': 1,
              'parity': 'N', 'timeout': 1.0, 'clear_HUPCL': False}
    dev = Sonofresco(serial)  # type: ignore[arg-type]
    for msg in (b'B0\r', b'10\r', b'01', b'01\r01\r', b'\xff\r'):
        with pytest.raises(ForbiddenFrame):
            dev.send(msg)
        with pytest.raises(ForbiddenFrame):
            dev.send_await(msg)


def test_write_boundary_refuses_forbidden_frames() -> None:
    serial = {'port': '/dev/null', 'baudrate': 9600, 'bytesize': 8, 'stopbits': 1,
              'parity': 'N', 'timeout': 1.0, 'clear_HUPCL': False}
    dev = Sonofresco(serial)  # type: ignore[arg-type]

    class FakeWriter:
        def __init__(self) -> None:
            self.data: list[bytes] = []

        def write(self, b: bytes) -> None:
            self.data.append(b)

        async def drain(self) -> None:
            return None

    w = FakeWriter()
    for msg in (b'B0\r', b'10\r', b'01\r01\r', b'01', b'00\r', b'01\r', b'05\r'):
        asyncio.run(dev.write(w, msg))  # type: ignore[arg-type]
    assert w.data == [b'00\r', b'01\r', b'05\r']


def lose_link(dev: Sonofresco) -> None:
    dev._running = True  # pylint: disable=protected-access
    dev.reset_readings()  # serial link lost while running


def reconnect(dev: Sonofresco) -> None:
    async def run() -> None:
        dev._on_connected()  # pylint: disable=protected-access
        assert dev._poll_task is not None  # pylint: disable=protected-access
        dev._poll_task.cancel()  # pylint: disable=protected-access
    asyncio.run(run())


def timer_frame(seconds: int, temp: int = 150) -> bytes:
    return f'02{temp:03d}\r03{seconds // 60:02X}:{seconds % 60:02X}\r'.encode('ascii')


def test_link_loss_mid_roast_keeps_the_roast() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    dev.handle_data(timer_frame(0))
    clock.now += 100
    dev.handle_data(timer_frame(100))
    lose_link(dev)
    assert dev.roast_active
    assert dev.getBT() == -1  # no stale temperature while the link is down
    clock.now += 60
    reconnect(dev)
    dev.handle_data(timer_frame(160))
    dev.handle_data(b'040748\r')
    assert events == ['charge', 'drop']  # one roast: no stop, no second CHARGE


def test_no_stop_right_after_a_reconnect() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    dev.handle_data(timer_frame(0))
    lose_link(dev)
    clock.now += 600
    reconnect(dev)
    clock.now += 4  # first poll after the reconnect, no timer frame yet
    dev._check_idle()  # pylint: disable=protected-access
    assert events == ['charge']
    clock.now += dev.OFF_GAP  # the roaster really is idle: it finished while the link was down
    dev.handle_data(b'01001\r')
    dev._check_idle()  # pylint: disable=protected-access
    assert events == ['charge', 'off']


def test_silent_link_does_not_end_the_roast() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    dev.handle_data(timer_frame(0))
    clock.now += dev.OFF_GAP + 2  # nothing at all arrives: the link is dead, not the roast
    dev._check_idle()  # pylint: disable=protected-access
    assert events == ['charge']


def test_new_roast_started_during_an_outage_ends_the_old_recording_first() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    dev.handle_data(timer_frame(0))
    clock.now += 300
    dev.handle_data(timer_frame(300))
    lose_link(dev)
    clock.now += 900
    reconnect(dev)
    dev.handle_data(timer_frame(120))
    assert events == ['charge', 'off', 'charge']


def test_short_timer_gap_is_not_a_new_roast() -> None:
    events: list[str] = []
    clock = FakeClock()
    dev, _ = make_device(events, clock)
    dev.handle_data(timer_frame(0))
    clock.now += 8  # longer than the tracker's idle gap, timer ran on
    dev.handle_data(timer_frame(8))
    assert events == ['charge']


def test_connecting_mid_roast_marks_charge() -> None:
    # intended: ON while a roast runs starts the recording with CHARGE
    events: list[str] = []
    dev, _ = make_device(events, FakeClock())
    dev.handle_data(timer_frame(240))
    assert events == ['charge']


def test_intentional_stop_reports_no_off() -> None:
    events: list[str] = []
    dev, _ = make_device(events, FakeClock())
    dev._running = False  # pylint: disable=protected-access
    dev.handle_data(b'02050\r0300:00\r')
    dev.reset_readings()
    assert 'off' not in events


def test_off_stops_recording() -> None:
    from types import SimpleNamespace
    from artisanlib.canvas import tgraphcanvas
    stopped: list[bool] = []
    fake = SimpleNamespace(stopRecorderIfRecording=lambda: stopped.append(True))
    tgraphcanvas.sonofrescoOff(fake)  # type: ignore[arg-type]
    assert stopped


# --- CHARGE lifecycle on the canvas (bound to one recording) and saved extra-device assignments ---

def _fake_canvas() -> tuple[Any, Any, list[int]]:
    from types import SimpleNamespace
    from artisanlib import canvas as cv
    marks: list[int] = []
    fake = SimpleNamespace(flagstart=True, recordingGeneration=1, timeindex=[-1, 0, 0, 0, 0, 0, 0, 0],
                           timex=[], markCharge=lambda: marks.append(1))
    fake.sonofrescoMarkCharge = lambda gen: cv.tgraphcanvas.sonofrescoMarkCharge(fake, gen)  # type: ignore[arg-type]
    return cv, fake, marks


def test_pending_charge_waits_without_cap_until_first_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    cv, fake, marks = _fake_canvas()
    timers: list[Callable[[], None]] = []
    monkeypatch.setattr(cv.QTimer, 'singleShot', lambda _ms, fn: timers.append(fn))
    cv.tgraphcanvas.sonofrescoMarkCharge(fake, 1)
    for _ in range(100):  # far beyond the old 20 s cap
        assert len(timers) == 1
        timers.pop()()
    assert not marks and len(timers) == 1
    fake.timex.append(0.5)
    timers.pop()()
    assert marks == [1]


def test_pending_charge_dropped_when_recording_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    cv, fake, marks = _fake_canvas()
    timers: list[Callable[[], None]] = []
    monkeypatch.setattr(cv.QTimer, 'singleShot', lambda _ms, fn: timers.append(fn))
    cv.tgraphcanvas.sonofrescoMarkCharge(fake, 1)
    fake.recordingGeneration = 3  # stopped and restarted
    fake.timex.append(0.5)
    timers.pop()()
    assert not marks and not timers


def test_saved_sonofresco_extra_device_becomes_virtual() -> None:
    from artisanlib.device_registry import DEVICE_ID_VIRTUAL, get_device_id
    sono = get_device_id('Sonofresco BT')
    src = (Path(__file__).parents[3] / "artisanlib" / 'main.py').read_text(encoding='utf-8')
    assert src.count("DEVICE_ID_VIRTUAL if x == get_device_id('Sonofresco BT')") == 2
    assert sono != DEVICE_ID_VIRTUAL


# --- Auto DROP: the roaster's end-roast frame is the only DROP ---

def _drop_canvas(device: int) -> tuple[Any, Any]:
    from unittest.mock import MagicMock
    from artisanlib.canvas import tgraphcanvas
    fake = MagicMock()
    fake.device = device
    fake.timeindex = [0, 0, 0, 0, 0, 0, 0, 0]
    fake.timex = [0.0, 400.0]
    fake.autoDropFlag = True
    fake.autoDROPenabled = True
    fake.recordingGeneration = 1
    fake.roasterMarksDrop = lambda: tgraphcanvas.roasterMarksDrop(fake)
    return tgraphcanvas, fake


@pytest.mark.parametrize(('device', 'detects'), [(212, False), (1, True)])
def test_auto_drop_detection(device: int, detects: bool) -> None:
    canvas, fake = _drop_canvas(device)
    assert canvas.autoDropDetection(fake) is detects
    src = (Path(__file__).parents[3] / 'artisanlib' / 'canvas.py').read_text(encoding='utf-8')
    assert 'if self.autoDropIdx == 0 and self.autoDropDetection() and ' in src


@pytest.mark.parametrize(('device', 'marks'), [(212, 0), (1, 1)])
def test_stopping_the_recorder_marks_no_drop(device: int, marks: int) -> None:
    canvas, fake = _drop_canvas(device)
    canvas.OffRecorder(fake)
    assert fake.markDrop.call_count == marks


# --- only the Sonofresco device may write to the roaster port ---

def _serial_fake(device: int, comport: str = '/dev/cu.Roaster-12oz', is_open: bool = False) -> Any:
    from unittest.mock import MagicMock
    fake = MagicMock()
    fake.aw.qmc.device = device
    fake.aw.ser.comport = '/dev/cu.Roaster-12oz'
    fake.comport = comport
    fake.SP.is_open = is_open
    return fake


@pytest.mark.parametrize('command', ['B0', b'B0\r'])
def test_serial_command_is_refused(command: str | bytes) -> None:
    from artisanlib.comm import serialport
    fake = _serial_fake(212, is_open=True)
    serialport.sendTXcommand(fake, command)
    fake.SP.write.assert_not_called()
    fake.openport.assert_not_called()
    fake.aw.qmc.adderror.assert_called_once()


@pytest.mark.parametrize('cls', ['serialport', 'extraserialport'])
def test_roaster_port_is_not_opened_by_other_code(cls: str) -> None:
    from artisanlib import comm
    fake = _serial_fake(212)
    getattr(comm, cls).openport(fake)
    fake.SP.open.assert_not_called()


@pytest.mark.parametrize(('device', 'comport'), [(1, '/dev/cu.Roaster-12oz'), (212, '/dev/cu.usbserial-10')])
def test_other_ports_still_open(device: int, comport: str) -> None:
    from artisanlib.comm import serialport
    fake = _serial_fake(device, comport)
    serialport.openport(fake)
    fake.SP.open.assert_called_once()


def test_connecting_closes_a_port_left_open(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock
    from artisanlib import sonofresco
    from artisanlib.canvas import tgraphcanvas
    monkeypatch.setattr(sonofresco, 'Sonofresco', MagicMock())
    fake = MagicMock()
    fake.aw.sonofresco = None
    tgraphcanvas.connectSonofresco(fake)
    fake.aw.ser.closeport.assert_called_once()


# --- macOS builds ship the Bluetooth helper ---

ROOT = Path(__file__).parents[4]


def test_macos_build_script_builds_the_helper_first() -> None:
    script = (ROOT / 'src' / 'build-macos3.sh').read_text(encoding='utf-8')
    assert -1 < script.find('../tools/sonofresco/build.sh') < script.find('pyinstaller -y')


@pytest.mark.skipif(sys.platform != 'darwin' or shutil.which('swiftc') is None, reason='needs swiftc on macOS')
def test_helper_is_built_for_both_mac_architectures(tmp_path: Path) -> None:
    for name in ('build.sh', 'sfbluetooth.swift'):
        shutil.copy(ROOT / 'tools' / 'sonofresco' / name, tmp_path / name)
    subprocess.run(['bash', str(tmp_path / 'build.sh')], check=True, capture_output=True, timeout=600)
    archs = subprocess.run(['lipo', '-archs', str(tmp_path / 'sfbluetooth')], check=True, capture_output=True, text=True)
    assert sorted(archs.stdout.split()) == ['arm64', 'x86_64']


def test_helper_that_cannot_run_falls_back_to_the_serial_port(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from artisanlib import sonofresco
    from artisanlib.async_comm import AsyncComm
    helper = tmp_path / 'sfbluetooth'
    helper.write_bytes(b'\x00\x01 not an executable')
    helper.chmod(0o755)
    monkeypatch.setattr(sonofresco, 'find_helper', lambda: str(helper))
    opened: list[str] = []

    async def serial_open(url: str, **_kwargs: object) -> str:
        opened.append(url)
        return 'streams'

    monkeypatch.setattr(AsyncComm, 'open_serial_connection', staticmethod(serial_open))
    dev, _ = make_device([], FakeClock())
    assert asyncio.run(dev.open_serial_connection('/dev/cu.Roaster-12oz')) == 'streams'  # type: ignore[comparison-overlap]
    assert opened == ['/dev/cu.Roaster-12oz']
