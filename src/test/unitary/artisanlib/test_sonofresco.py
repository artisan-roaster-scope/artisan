"""Unit tests for artisanlib.sonofresco: frame parsing, roast tracking and the read-only guard.

The replay tests feed frames recorded from two real Sonofresco roasters (12oz and 1kg, one
simultaneous roast, 2026-12-14) through the parser and tracker. No hardware is needed.
Each line of the data files is `<epoch seconds> <I|O> <payload>`: I = roaster to host, O = host to roaster.
"""

from pathlib import Path

import asyncio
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
    dev.send = written.append  # type: ignore[method-assign]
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
    dev._check_idle(clock())  # pylint: disable=protected-access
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


def test_link_loss_mid_roast_reports_off() -> None:
    events: list[str] = []
    dev, _ = make_device(events, FakeClock())
    dev._running = True  # pylint: disable=protected-access
    dev.handle_data(b'02050\r0300:00\r')
    assert dev.roast_active
    dev.reset_readings()  # serial link lost while running
    assert not dev.roast_active
    assert events[-1] == 'off'


def test_intentional_stop_reports_no_off() -> None:
    events: list[str] = []
    dev, _ = make_device(events, FakeClock())
    dev._running = False  # pylint: disable=protected-access
    dev.handle_data(b'02050\r0300:00\r')
    dev.reset_readings()
    assert 'off' not in events


def test_extra_only_unit_does_not_stop_main_device_recording() -> None:
    from types import SimpleNamespace
    from artisanlib.canvas import tgraphcanvas
    stopped: list[bool] = []
    fake = SimpleNamespace(device=0, aw=SimpleNamespace(sonofresco={'a': SimpleNamespace(roast_active=False)}),
                           stopRecorderIfRecording=lambda: stopped.append(True))
    tgraphcanvas.sonofrescoOff(fake)  # type: ignore[arg-type]
    assert not stopped
    fake.device = 212
    tgraphcanvas.sonofrescoOff(fake)  # type: ignore[arg-type]
    assert stopped
