"""COFFEE DISCOVERY timer integration with the Artisan recorder."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6.QtCore import QCoreApplication

_app = QCoreApplication.instance() or QCoreApplication([])
_app.artisanviewerMode = False

from artisanlib.canvas import tgraphcanvas


class ACS13ATimerTests(unittest.TestCase):
    def test_timer_on_marks_charge_after_manual_start(self) -> None:
        canvas = Mock()
        canvas.device = 212
        canvas.aw = SimpleNamespace(ser=SimpleNamespace(shinko_timer_sync=True,
            shinko_timer_on_event='CHARGE', shinko_timer_auto_start=True))
        canvas.flagstart = True
        canvas.timeindex = [-1, 0, 0, 0, 0, 0, 0, 0]

        tgraphcanvas.shinkoTimerStateTrigger(canvas, True)

        canvas.ToggleRecorder.assert_not_called()
        canvas.markShinkoTimerCharge.assert_called_once_with()

    def test_timer_events_can_leave_recording_under_manual_control(self) -> None:
        canvas = Mock()
        canvas.device = 212
        canvas.aw = SimpleNamespace(ser=SimpleNamespace(shinko_timer_sync=True,
            shinko_timer_on_event='CHARGE', shinko_timer_off_event='DROP',
            shinko_timer_auto_start=False, shinko_timer_auto_stop=False))
        canvas.flagstart = True
        canvas.timeindex = [0, 0, 0, 0, 0, 0, 0, 0]

        tgraphcanvas.shinkoTimerStateTrigger(canvas, False)

        canvas.markDrop.assert_called_once_with()
        canvas.ToggleRecorder.assert_not_called()

    def test_upstream_sr900_device_ignores_shinko_timer_events(self) -> None:
        canvas = Mock()
        canvas.device = 209

        tgraphcanvas.shinkoTimerStateTrigger(canvas, True)

        canvas.ToggleRecorder.assert_not_called()
        canvas.markShinkoTimerCharge.assert_not_called()
