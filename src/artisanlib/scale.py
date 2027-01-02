#
# ABOUT
# Scale support for artisan scope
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
# MAINTAINER
# Marko Luther, 2026
#
# AUTHOR
# Marko Luther, 2025

import time as libtime
import logging
from enum import IntEnum, unique
from collections.abc import Callable
from typing import Final

from PyQt6.QtCore import Qt, QObject, pyqtSignal, pyqtSlot, QTimer

_log: Final[logging.Logger] = logging.getLogger(__name__)



#  tuples (model name, connection type) with connection type from {0: BT, 1: WiFi, 2: Serial}
SUPPORTED_SCALES:Final[list[tuple[str,int]]] = [
    ('Acaia Bluetooth', 0),
    ('Acaia Serial', 1),
    ('MT-SICS Serial', 2)
]

ScaleSpec = tuple[str,str] # scale name, scale id (eg. ble address or serial port)
ScaleSpecs = list[ScaleSpec]

# STABLE_TIMER_PERIOD
STABLE_TIMER_PERIOD:Final[int] = 500 # (milliseconds) period to wait until new (unstable) weight stabilized before forwarding the new reading via scale_stable_weight_changed signals (> the scale update period!)
MIN_TIME_BETWEEN_STABLE_WEIGHTS:Final[float] = 0.3 # (seconds) to filter wrongly tagged weight changes as stable, stable weights that arrive earlier than this period after the last one are forwarded as unstable weights
MIN_DELTA_BETWEEN_STABLE_WEIGHTS:Final[float] = 20 # stable weight with a delta larger than this to the previous stable weight are forwarded as unstable first


@unique
class STATE_ACTION(IntEnum):
    DISCONNECTED = 0        # scale got disconnected
    CONNECTED = 1           # scale got connected
    #
    RELEASED = 2            # scale got released from task
    ASSIGNED_GREEN = 3      # scale got assigned to the green weighing task
    ASSIGNED_ROASTED = 4    # scale got assigned to the roasted weighing task
    #
    ZONE_ENTER = 5          # scale weight entered target area with acceptable accuracy
    ZONE_EXIT = 6           # scale weight left target area with acceptable accuracy
    SWAP_ENTER = 7          # scale empty for bucket swap
    SWAP_EXIT = 8           # scale no longer empty after bucket swap
    TARGET_ENTER = 9        # scale weight entered the 100% target zone
    TARGET_EXIT = 10        # scale weight left the 100% target zone
    OK_ENTER = 11           # scale OK confirmation dialog started
    OK_EXIT = 12            # scale OK confirmation dialog successfully ended with task confirmation
    CANCEL_ENTER = 13       # scale CANCEL confirmation dialog started
    CANCEL_EXIT = 14        # scale CANCEL confirmation dialog successfully ended with task cancellation
    INTERRUPTED = 15        # scale operation interrupted by push-to-cancel guesture
    COMPONENT_CHANGED = 16  # weight items blend component changed
    #
    TARE = 17               # tare send from app



# NOTE: this class and all subclasses are not allowed to hold __slots__
class Scale(QObject):

    scanned_signal = pyqtSignal(list)               # delivers discovered device details
    weight_changed_signal = pyqtSignal(float, bool) # delivers new weight in g with decimals for accurate
                                                    #   conversion and flag indicating stable readings
    weight_error_signal = pyqtSignal(str)           # delivers weight error message
    tare_pressed_signal = pyqtSignal()              # issued on tare button pressed
    battery_changed_signal = pyqtSignal(int)        # delivers new battery level in %
    connected_signal = pyqtSignal()                 # issued on connect
    disconnected_signal = pyqtSignal()              # issued on disconnect

    def __init__(self, model:int, ident:str|None = None, name:str|None = None):
        super().__init__()
        self.model = model
        self.ident = ident
        self.name = name
        #-
        self._stable_only: bool = False # True if scale reports only stable readings
        self._assigned: bool = False

    def set_model(self, model:int) -> None:
        self.model = model

    def get_model(self) -> int:
        return self.model

    def set_ident(self, ident:str|None) -> None:
        self.ident = ident

    def get_ident(self) -> str|None:
        return self.ident

    def set_name(self, name:str|None) -> None:
        self.name = name

    def get_name(self) -> str|None:
        return self.name

    def set_assigned(self, assigned:bool) -> None:
        self._assigned = assigned

    def is_assigned(self) -> bool:
        return self._assigned

    def is_stable_only(self) -> bool:
        return self._stable_only

    #---

    def scan(self) -> None:
        pass

    def connect_scale(self, device_logging:bool) -> None:
        pass

    def disconnect_scale(self) -> None:
        pass

    def tare_scale(self) -> None:
        pass

    def is_connected(self) -> bool: # pylint: disable=no-self-use
        return False

    # weight in g
    def max_weight(self) -> float: # pylint: disable=no-self-use
        return 0

    # readability in g
    def readability(self) -> float: # pylint: disable=no-self-use
        return 0

    # accuracy in g
    def repeatability(self) -> float: # pylint: disable=no-self-use
        return 0

    def signal_user(self, action:STATE_ACTION) -> None:
        pass

    def enable_streaming(self) -> None:
        pass

    def disable_streaming(self) -> None:
        pass


class ScaleManager(QObject):

    # triggered from clients:

    scan_scale1_signal = pyqtSignal(int)
    # use model=-1 to reset the scale (unused)
    # scales marked assigned (in use) cannot be set nor disconnected
    # note set setting a scale to a new configuration will disconnect from a previously connected scale
    set_scale1_signal = pyqtSignal(int, str, str) # set scale1 to model, ident and name
    connect_scale1_signal = pyqtSignal(bool) # if argument is True, device logging is activated for scale 1
    disconnect_scale1_signal = pyqtSignal()  # only disconnect scale1 if it is available and no WeightManager:weight_changed_signal is connected
    tare_scale1_signal = pyqtSignal()
    signal_user_scale1_signal = pyqtSignal(int)
    reserve_scale1_signal = pyqtSignal()
    release_scale1_signal = pyqtSignal()

    scan_scale2_signal = pyqtSignal(int)
    # use model=-1 to reset the scale (unused)
    # scales marked assigned (in use) cannot be set nor disconnected
    # note set setting a scale to a new configuration will disconnect from a previously connected scale
    set_scale2_signal = pyqtSignal(int, str, str) # set scale2 to model, ident and name
    connect_scale2_signal = pyqtSignal(bool) # if argument is True, device logging is activated for scale 2
    disconnect_scale2_signal = pyqtSignal()  # only disconnect scale2 if it is available and no WeightManager:weight_changed_signal is connected
    tare_scale2_signal = pyqtSignal()
    signal_user_scale2_signal = pyqtSignal(int)
    reserve_scale2_signal = pyqtSignal()
    release_scale2_signal = pyqtSignal()

    #

    emit_last_weight_signal = pyqtSignal()
    disconnect_all_signal = pyqtSignal()
    connect_all_signal = pyqtSignal(bool) # if argument is True, device logging is activated for scales


    # subscribed by clients:

    scale1_scanned_signal = pyqtSignal(list) # ScaleSpecs
    scale1_connected_signal = pyqtSignal()
    scale1_disconnected_signal = pyqtSignal()
    scale1_weight_changed_signal = pyqtSignal(int)         # in g : weight changed (stable or unstable)
    scale1_stable_weight_changed_signal = pyqtSignal(int)  # in g : stable weight changed
    scale1_tare_pressed_signal = pyqtSignal()

    scale2_scanned_signal = pyqtSignal(list) # ScaleSpecs
    scale2_connected_signal = pyqtSignal()
    scale2_disconnected_signal = pyqtSignal()
    scale2_weight_changed_signal = pyqtSignal(int)         # in g : weight changed (stable or unstable)
    scale2_stable_weight_changed_signal = pyqtSignal(int)  # in g : stable weight changed
    scale2_tare_pressed_signal = pyqtSignal()

    available_signal = pyqtSignal()    # issued if the first scale freshly connects or an already connected but assigned scale gets released from its assignment
    unavailable_signal = pyqtSignal()  # issued if the last available scale disconnects or gets assigned


    # NOTE: scale_manager and especially the scale1/scale2 objects need to be allocated in the main event loop (allocated in the app, never in a QDialog)!

    def __init__(self, connected_handler:Callable[[str, str], None], disconnected_handler:Callable[[str, str], None]) -> None:
        super().__init__()
        self._logging: bool = False

        self.connected_handler = connected_handler
        self.disconnected_handler = disconnected_handler
        self.scale1: Scale|None = None
        self.scale2: Scale|None = None
        self.available:bool = False # true if any of the both scales is connected but not assigned

        self.scan_scale1_signal.connect(self.scan_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # xtype: ignore[call-arg]
        self.set_scale1_signal.connect(self.set_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.connect_scale1_signal.connect(self.connect_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.disconnect_scale1_signal.connect(self.disconnect_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.tare_scale1_signal.connect(self.tare_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.signal_user_scale1_signal.connect(self.signal_user_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.reserve_scale1_signal.connect(self.reserve_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.release_scale1_signal.connect(self.release_scale1_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]

        self.scan_scale2_signal.connect(self.scan_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.set_scale2_signal.connect(self.set_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.connect_scale2_signal.connect(self.connect_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.disconnect_scale2_signal.connect(self.disconnect_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.tare_scale2_signal.connect(self.tare_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.signal_user_scale2_signal.connect(self.signal_user_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.reserve_scale2_signal.connect(self.reserve_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.release_scale2_signal.connect(self.release_scale2_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]

        self.emit_last_weight_signal.connect(self.emit_last_weight_signal_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.disconnect_all_signal.connect(self.disconnect_all_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]
        self.connect_all_signal.connect(self.connect_all_slot, type=Qt.ConnectionType.QueuedConnection) # Xtype: ignore[call-arg]

        self.scale1_last_weight:int|None = None     # in g; cleared by arrival of fresh non-stable weights, holding last weight to-be-come stable_weight
        self.scale1_stable_reading_timer = QTimer()
        self.scale1_stable_reading_timer.setSingleShot(True)
        self.scale1_stable_reading_timer.timeout.connect(self.scale1_stable_reading_timer_slot)
        self.scale1_last_stable_weight_received:float = 0 # time when last stable weight was received

        self.scale1_last_weight_sent:int|None = None # the last weight the scale sent to Artisan

        self.scale2_last_weight:int|None = None    # in g; cleared by arrival of fresh non-stable weights, holding last weight to-be-come stable_weight
        self.scale2_stable_reading_timer = QTimer()
        self.scale2_stable_reading_timer.setSingleShot(True)
        self.scale2_stable_reading_timer.timeout.connect(self.scale2_stable_reading_timer_slot)
        self.scale2_last_stable_weight_received:float = 0 # time when last stable weight was received

        self.scale2_last_weight_sent:int|None = None # the last weight the scale sent to Artisan

    def _get_scale(self, model:int, ident:str, name:str) -> Scale|None:
        if model == 0:
            from artisanlib.acaia import AcaiaBluetooth
            return AcaiaBluetooth(model, ident, name, lambda : self.connected_handler(ident, name), lambda : self.disconnected_handler(ident, name),
                stable_only=False, decimals=0)
        if model == 1:
            from artisanlib.acaia import AcaiaSerial
            return AcaiaSerial(model, ident, name, lambda : self.connected_handler(ident, name), lambda : self.disconnected_handler(ident, name),
                stable_only=False, decimals=0)
        if model == 2:
            from artisanlib.mtsics import MTSICSSerial
            return MTSICSSerial(model, ident, name, lambda : self.connected_handler(ident, name), lambda : self.disconnected_handler(ident, name))
        return None

    # returns readability of the connected scale_nr (0 or 1) if connected and otherwise 0
    def readability(self, scale_nr:int) -> float:
        if scale_nr == 1 and self.scale1 is not None:
            return self.scale1.readability()
        if scale_nr == 2 and self.scale2 is not None:
            return self.scale2.readability()
        return 0

    # returns accuracy of the connected scale_nr (0 or 1) if connected and otherwise 0
    def repeatability(self, scale_nr:int) -> float:
        if scale_nr == 1 and self.scale1 is not None:
            return self.scale1.repeatability()
        if scale_nr == 2 and self.scale2 is not None:
            return self.scale2.repeatability()
        return 0

#- scale 1

    def is_scale1_configured(self) -> bool:
        return self.scale1 is not None

    def is_scale1_connected(self) -> bool:
        return self.scale1 is not None and self.scale1.is_connected()

    def get_scale1_id(self) -> str|None:
        if self.scale1 is not None and self.scale1.is_connected():
            return self.scale1.get_ident()
        return None

    def get_scale1_name(self) -> str:
        if self.scale1 is not None and self.scale1.is_connected():
            return self.scale1.get_name() or ''
        return ''

    def reset_scale1(self) -> None:
        if self.scale1 is not None:
            if self.scale1.is_assigned():
                return
            self._disconnect_scale(self.scale1)
            try:
                self.scale1.scanned_signal.disconnect(self.scale1_scanned_slot)
                self.scale1.connected_signal.disconnect(self.scale1_connected_slot)
                self.scale1.disconnected_signal.disconnect(self.scale1_disconnected_slot)
                self.scale1.weight_changed_signal.disconnect(self.scale1_weight_changed_slot)
                self.scale1.tare_pressed_signal.disconnect(self.scale1_tare_pressed_slot)
                #-
                self.scale1.connected_signal.disconnect(self.update_availability)
                self.scale1.disconnected_signal.disconnect(self.update_availability)
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            self.scale1 = None
            self.scale1_last_weight = None

    @pyqtSlot(int,str,str)
    def set_scale1_slot(self, model:int, ident:str, name:str) -> None:
        if self.scale1 is not None:
            if (self.scale1.is_assigned() or # scale in use or
                # scale connected and model/ident/name match
                (self.scale1.is_connected() and
                 self.scale1.get_model() == model and
                 self.scale1.get_ident() == ident and
                 self.scale1.get_name() == name)):
                return
            self.reset_scale1()
        self.scale1 = self._get_scale(model, ident, name)
        if self.scale1 is not None:
            self.scale1_last_weight = None
            #-
            self.scale1.scanned_signal.connect(self.scale1_scanned_slot)
            self.scale1.connected_signal.connect(self.scale1_connected_slot)
            self.scale1.disconnected_signal.connect(self.scale1_disconnected_slot)
            self.scale1.weight_changed_signal.connect(self.scale1_weight_changed_slot)
            self.scale1.tare_pressed_signal.connect(self.scale1_tare_pressed_slot)
            #-
            self.scale1.connected_signal.connect(self.update_availability)
            self.scale1.disconnected_signal.connect(self.update_availability)


    @pyqtSlot(int)
    def scan_scale1_slot(self, model:int) -> None:
        if model in {0, 1, 2}: # Acaia Bluetooth or Serial, or MT-SICS Serial
            self.set_scale1_slot(model, '', '')
            if self.scale1 is not None:
                self.scale1.scan()

    @pyqtSlot(bool)
    def connect_scale1_slot(self, device_logging:bool) -> None:
        self._logging = device_logging
        if self.scale1 is not None and not self.scale1.is_connected():
            self.scale1.connect_scale(device_logging)

    @pyqtSlot()
    def disconnect_scale1_slot(self) -> None:
        if (self.scale1 is not None and not self.scale1.is_assigned() and
                self.receivers(self.scale1_weight_changed_signal) < 1):
            self._disconnect_scale(self.scale1)

    @pyqtSlot()
    def tare_scale1_slot(self) -> None:
        if self.scale1 is not None:
            self.scale1.tare_scale()
            self.scale1.signal_user(STATE_ACTION.TARE)

    @pyqtSlot(int)
    def signal_user_scale1_slot(self, action:STATE_ACTION) -> None:
        if self.scale1 is not None:
            self.scale1.signal_user(action)

    @pyqtSlot()
    def reserve_scale1_slot(self) -> None:
        if self.scale1 is not None:
            self.scale1.enable_streaming()
            self.scale1.set_assigned(True)
            self.update_availability()
            _log.debug('scale1 reserved')

    @pyqtSlot()
    def release_scale1_slot(self) -> None:
        if self.scale1 is not None:
            self.scale1.disable_streaming()
            self.scale1.set_assigned(False)
            self.update_availability()
            _log.debug('scale1 released')


    @pyqtSlot(list)
    def scale1_scanned_slot(self, scales:ScaleSpecs) -> None:
        self.scale1_scanned_signal.emit(scales)

    @pyqtSlot()
    def scale1_connected_slot(self) -> None:
        self.scale1_connected_signal.emit()
        QTimer.singleShot(350, self.scale1_signal_connected)

    @pyqtSlot()
    def scale1_signal_connected(self) -> None:
        if self.scale1 is not None:
            self.scale1.signal_user(STATE_ACTION.CONNECTED)

    @pyqtSlot()
    def scale1_disconnected_slot(self) -> None:
        self.scale1_stable_reading_timer.stop() # prevent weight changes being send after disconnect
        self.scale1_disconnected_signal.emit()

    ## try to catch a last non-stable weight change and send as stable state
    # weight in g
    @pyqtSlot(float, bool)
    def scale1_weight_changed_slot(self, weight:float, stable:bool) -> None:
        if self._logging:
            _log.debug('scale1_weight_changed_slot(%s,%s)',weight,stable)
        toa:float = libtime.time()
        prev_last_weight_sent = self.scale1_last_weight_sent
        self.scale1_last_weight_sent = round(weight)
        if (stable and
                # stable weights received short after a previous one are sent as unstable first (later captchered by the timer)
                (toa - self.scale1_last_stable_weight_received) > MIN_TIME_BETWEEN_STABLE_WEIGHTS and
                (prev_last_weight_sent is None or abs(self.scale1_last_weight_sent - prev_last_weight_sent) < MIN_DELTA_BETWEEN_STABLE_WEIGHTS)):
            self.scale1_last_stable_weight_received = toa
            # we expect at least one unstable weight after a stable one (which in turn is turned into a stable reading by the scale1_stable_reading_timer!)
            self.scale1_last_weight = None # prevent earlier non-stable weights to be send delayed as stable via the timer
            self.scale1_stable_reading_timer.stop() # we stop a pending timer not to have it deliver outdated data as stable
            # weights marked as stable by the scale are immediately forwarded as stable weights
            self.scale1_weight_changed_signal.emit(self.scale1_last_weight_sent)
            self.scale1_stable_weight_changed_signal.emit(self.scale1_last_weight_sent)
            if self._logging:
                _log.debug('stable1 emit: %s',self.scale1_last_weight_sent)
        else:
            if self._logging:
                _log.debug('STABLE->UNSTABLE1 %s, %s', stable and (toa - self.scale1_last_stable_weight_received) > MIN_TIME_BETWEEN_STABLE_WEIGHTS, stable and (prev_last_weight_sent is None or abs(self.scale1_last_weight_sent - prev_last_weight_sent) < MIN_DELTA_BETWEEN_STABLE_WEIGHTS))
            self.scale1_last_weight = self.scale1_last_weight_sent
            # fed into our stable weight timer system to ensure that the "last one" is also emitted as stable weight
            self.scale1_stable_reading_timer.start(STABLE_TIMER_PERIOD) # start/restart stable weight timer
            # non-stable weights are immediately forwarded as regular weight updates to keep the display fluid
            if self._logging:
                _log.debug('unstable1 emit: %s',self.scale1_last_weight_sent)
            self.scale1_weight_changed_signal.emit(self.scale1_last_weight_sent)

    def scale1_tare_pressed_slot(self) -> None:
        self.scale1_tare_pressed_signal.emit()

    @pyqtSlot()
    def scale1_stable_reading_timer_slot(self) -> None:
        if self.scale1_last_weight is not None:
            if self._logging:
                _log.debug('artificial stable1 emit: %s',self.scale1_last_weight)
            self.scale1_weight_changed_signal.emit(self.scale1_last_weight)
            self.scale1_stable_weight_changed_signal.emit(self.scale1_last_weight)

    def get_scale1_last_weight(self) -> int|None:
        return self.scale1_last_weight_sent

    def scale1_emit_last_weight(self) -> None:
        last_weight = self.get_scale1_last_weight()
        if last_weight is not None:
            self.scale1_weight_changed_signal.emit(last_weight)



#- scale 2

    def is_scale2_configured(self) -> bool:
        return self.scale2 is not None

    def is_scale2_connected(self) -> bool:
        return self.scale2 is not None and self.scale2.is_connected()

    def get_scale2_id(self) -> str|None:
        if self.scale2 is not None and self.scale2.is_connected():
            return self.scale2.get_ident()
        return None

    def get_scale2_name(self) -> str:
        if self.scale2 is not None and self.scale2.is_connected():
            return self.scale2.get_name() or ''
        return ''

    def reset_scale2(self) -> None:
        if self.scale2 is not None:
            if self.scale2.is_assigned():
                return
            self._disconnect_scale(self.scale2)
            try:
                self.scale2.scanned_signal.disconnect(self.scale2_scanned_slot)
                self.scale2.connected_signal.disconnect(self.scale2_connected_slot)
                self.scale2.disconnected_signal.disconnect(self.scale2_disconnected_slot)
                self.scale2.weight_changed_signal.disconnect(self.scale2_weight_changed_slot)
                self.scale2.tare_pressed_signal.disconnect(self.scale2_tare_pressed_slot)
                #-
                self.scale2.connected_signal.disconnect(self.update_availability)
                self.scale2.disconnected_signal.disconnect(self.update_availability)
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            self.scale2 = None
            self.scale2_last_weight = None

    @pyqtSlot(int,str,str)
    def set_scale2_slot(self, model:int, ident:str, name:str) -> None:
        if self.scale2 is not None:
            if (self.scale2.is_assigned() or # scale in use or
                # scale connected and model/ident/name match
                (self.scale2.is_connected() and
                 self.scale2.get_model() == model and
                 self.scale2.get_ident() == ident and
                 self.scale2.get_name() == name)):
                return
            self.reset_scale2()
        self.scale2= self._get_scale(model, ident, name)
        if self.scale2 is not None:
            self.scale2_last_weight = None
            #-
            self.scale2.scanned_signal.connect(self.scale2_scanned_slot)
            self.scale2.connected_signal.connect(self.scale2_connected_slot)
            self.scale2.disconnected_signal.connect(self.scale2_disconnected_slot)
            self.scale2.weight_changed_signal.connect(self.scale2_weight_changed_slot)
            self.scale2.tare_pressed_signal.connect(self.scale2_tare_pressed_slot)
            #-
            self.scale2.connected_signal.connect(self.update_availability)
            self.scale2.disconnected_signal.connect(self.update_availability)

    @pyqtSlot(int)
    def scan_scale2_slot(self, model:int) -> None:
        if model in {0, 1, 2}: # Acaia Bluetooth or Serial, or MT-SICS Serial
            self.set_scale2_slot(model, '', '')
            if self.scale2 is not None:
                self.scale2.scan()

    @pyqtSlot(bool)
    def connect_scale2_slot(self, device_logging:bool) -> None:
        self._logging = device_logging
        if self.scale2 is not None and not self.scale2.is_connected():
            self.scale2.connect_scale(device_logging)

    @pyqtSlot()
    def disconnect_scale2_slot(self) -> None:
        if (self.scale2 is not None and not self.scale2.is_assigned() and
                self.receivers(self.scale2_weight_changed_signal) < 1):
            self._disconnect_scale(self.scale2)

    @pyqtSlot()
    def tare_scale2_slot(self) -> None:
        if self.scale2 is not None:
            self.scale2.tare_scale()
            self.scale2.signal_user(STATE_ACTION.TARE)

    @pyqtSlot(int)
    def signal_user_scale2_slot(self, action:STATE_ACTION) -> None:
        if self.scale2 is not None:
            self.scale2.signal_user(action)

    @pyqtSlot()
    def reserve_scale2_slot(self) -> None:
        if self.scale2 is not None:
            self.scale2.enable_streaming()
            self.scale2.set_assigned(True)
            self.update_availability()
            _log.debug('scale2 reserved')

    @pyqtSlot()
    def release_scale2_slot(self) -> None:
        if self.scale2 is not None:
            self.scale2.disable_streaming()
            self.scale2.set_assigned(False)
            self.update_availability()
            _log.debug('scale2 released')


    @pyqtSlot(list)
    def scale2_scanned_slot(self, scales:ScaleSpecs) -> None:
        self.scale2_scanned_signal.emit(scales)

    @pyqtSlot()
    def scale2_connected_slot(self) -> None:
        self.scale2_connected_signal.emit()
        QTimer.singleShot(350, self.scale2_signal_connected)

    @pyqtSlot()
    def scale2_signal_connected(self) -> None:
        if self.scale2 is not None:
            self.scale2.signal_user(STATE_ACTION.CONNECTED)

    @pyqtSlot()
    def scale2_disconnected_slot(self) -> None:
        self.scale2_stable_reading_timer.stop() # prevent weight changes being send after disconnect
        self.scale2_disconnected_signal.emit()

    ## try to catch a last non-stable weight change and send as stable state
    # weight in g
    @pyqtSlot(float, bool)
    def scale2_weight_changed_slot(self, weight:float, stable:bool) -> None:
        if self._logging:
            _log.debug('scale2_weight_changed_slot(%s,%s)',weight,stable)
        toa:float = libtime.time()
        prev_last_weight_sent = self.scale2_last_weight_sent
        self.scale2_last_weight_sent = round(weight)
        if (stable and
                # stable weights received short after a previous one are sent as unstable first (later captchered by the timer)
                (toa - self.scale2_last_stable_weight_received) > MIN_TIME_BETWEEN_STABLE_WEIGHTS and
                (prev_last_weight_sent is None or abs(self.scale2_last_weight_sent - prev_last_weight_sent) < MIN_DELTA_BETWEEN_STABLE_WEIGHTS)):
            self.scale2_last_stable_weight_received = toa
            # we expect at least one unstable weight after a stable one (which in turn is turned into a stable reading by the scale2_stable_reading_timer!)
            self.scale2_last_weight = None # prevent earlier non-stable weights to be send delayed as stable via the timer
            self.scale2_stable_reading_timer.stop() # we stop a pending timer not to have it deliver outdated data as stable
            # weights marked as stable by the scale are immediately forwarded as stable weights
            self.scale2_weight_changed_signal.emit(self.scale2_last_weight_sent)
            self.scale2_stable_weight_changed_signal.emit(self.scale2_last_weight_sent)
            if self._logging:
                _log.debug('stable2 emit: %s',self.scale2_last_weight_sent)
        else:
            if self._logging:
                _log.debug('STABLE->UNSTABLE2 %s, %s', stable and (toa - self.scale2_last_stable_weight_received) > MIN_TIME_BETWEEN_STABLE_WEIGHTS, stable and (prev_last_weight_sent is None or abs(self.scale2_last_weight_sent - prev_last_weight_sent) < MIN_DELTA_BETWEEN_STABLE_WEIGHTS))
            self.scale2_last_weight = self.scale2_last_weight_sent
            # fed into our stable weight timer system to ensure that the "last one" is also emitted as stable weight
            self.scale2_stable_reading_timer.start(STABLE_TIMER_PERIOD) # start/restart stable weight timer
            # non-stable weights are immediately forwarded as regular weight updates to keep the display fluid
            if self._logging:
                _log.debug('unstable2 emit: %s',self.scale2_last_weight_sent)
            self.scale2_weight_changed_signal.emit(self.scale2_last_weight_sent)

    def scale2_tare_pressed_slot(self) -> None:
        self.scale2_tare_pressed_signal.emit()

    @pyqtSlot()
    def scale2_stable_reading_timer_slot(self) -> None:
        if self.scale2_last_weight is not None:
            if self._logging:
                _log.debug('artificial stable2 emit: %s',self.scale2_last_weight)
            self.scale2_weight_changed_signal.emit(self.scale2_last_weight)
            self.scale2_stable_weight_changed_signal.emit(self.scale2_last_weight)

    def get_scale2_last_weight(self) -> int|None:
        return self.scale2_last_weight_sent

    def scale2_emit_last_weight(self) -> None:
        last_weight = self.get_scale2_last_weight()
        if last_weight is not None:
            self.scale2_weight_changed_signal.emit(last_weight)

#--


    def is_available(self) -> bool:
        return self.available

    def scale1_available(self) -> bool:
        return self.scale1 is not None and self.scale1.is_connected() and not self.scale1.is_assigned()

    def scale2_available(self) -> bool:
        return self.scale2 is not None and self.scale2.is_connected() and not self.scale2.is_assigned()


####


    def update_availability(self) -> None:
        self.available = self.scale1_available() or self.scale2_available()
        if self.available:
            self.available_signal.emit()
        if not self.scale1_available() or not self.scale2_available():
            self.unavailable_signal.emit()

    @pyqtSlot()
    def update_availability_slot(self) -> None:
        self.update_availability()

    @staticmethod
    def _disconnect_scale(scale:Scale) -> None:
        if scale.is_connected():
            scale.signal_user(STATE_ACTION.DISCONNECTED)
            libtime.sleep(0.2) # wait a moment to have the disconnect signal being sent to the user
        scale.disconnect_scale()

    @pyqtSlot()
    def emit_last_weight_signal_slot(self) -> None:
        if self.scale1 is not None and self.scale1.is_connected():
            self.scale1_emit_last_weight()
        if self.scale2 is not None and self.scale2.is_connected():
            self.scale2_emit_last_weight()

    @pyqtSlot()
    def disconnect_all_slot(self) -> None:
        _log.debug('ScaleManager disconnect all')
        for scale in (self.scale1, self.scale2):
            if scale is not None:
                self._disconnect_scale(scale)

    @pyqtSlot(bool)
    def connect_all_slot(self, device_logging:bool) -> None:
        _log.debug('ScaleManager connect all')
        self.connect_scale1_slot(device_logging)
        libtime.sleep(0.2)
        self.connect_scale2_slot(device_logging)
