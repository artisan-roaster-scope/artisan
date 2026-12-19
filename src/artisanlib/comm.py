#
# ABOUT
# artisan scope device communication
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
# Marko Luther, 2023


__lazy_modules__ = {'threading', 'shlex', 'yoctopuce.yocto_api', 'Phidget22', 'Phidget22.Phidget',
    'Phidget22.Devices.Manager', 'Phidget22.Devices', 'Phidget22.Net', 'Phidget22.PhidgetException',
    'Phidget22.DeviceID', 'Phidget22.Devices.TemperatureSensor',
    'Phidget22.Devices.HumiditySensor', 'Phidget22.Devices.PressureSensor', 'Phidget22.Devices.VoltageRatioInput',
    'Phidget22.Devices.VoltageInput', 'Phidget22.Devices.DigitalInput', 'Phidget22.Devices.DigitalOutput',
    'Phidget22.Devices.VoltageOutput', 'Phidget22.Devices.RCServo', 'Phidget22.Devices.CurrentInput', 'Phidget22.Devices.Stepper',
    'Phidget22.Devices.FrequencyCounter', 'Phidget22.Devices.DCMotor', 'Phidget22.Devices.BLDCMotor' }


import os
import sys
import struct
import time as libtime
import numpy
import math
import shlex
import threading
import platform
import logging
from collections.abc import Callable
from typing import override, Final, Any, cast, TYPE_CHECKING

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow # pylint: disable=unused-import
    from artisanlib.colortrack import ColorTrack, ColorTrackBLE # pylint: disable=unused-import
    import serial # noqa: F401 # pylint: disable=unused-import
    from Phidget22.Phidget import Phidget # pylint: disable=unused-import
    from Phidget22.ThermocoupleType import ThermocoupleType # pylint: disable=unused-import
    from Phidget22.RTDType import RTDType # pylint: disable=unused-import
    from Phidget22.RTDWireSetup import RTDWireSetup # pylint: disable=unused-import
    from Phidget22.BridgeGain import BridgeGain # pylint: disable=unused-import
    from Phidget22 import TemperatureSensor, DeviceID # pylint: disable=unused-import
    from yoctopuce.yocto_voltageoutput import YVoltageOutput # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_currentloopoutput import YCurrentLoopOutput # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_relay import YRelay # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_servo import YServo # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_pwmoutput import YPwmOutput # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_api import YSensor # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_genericsensor import YGenericSensor # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_power import YPower # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_voltage import YVoltage # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_current import YCurrent # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_temperature import YTemperature # type: ignore[import-untyped] # pylint: disable=unused-import
    from yoctopuce.yocto_api import YMeasure # pylint: disable=unused-import
    from artisanlib.aillio_r1 import AillioR1 # pylint: disable=unused-import
    from artisanlib.aillio_r2 import AillioR2 # pylint: disable=unused-import


from artisanlib.shinko_acs13a import parse_pv_response, parse_read_response, pv_request, read_request, timer_state

from PyQt6.QtCore import Qt, QDateTime, QSemaphore, pyqtSlot
from PyQt6.QtGui import QIntValidator
from PyQt6.QtWidgets import (QApplication, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QVBoxLayout,
                             QLabel, QLineEdit,QPushButton, QWidget)
from PyQt6 import sip

from Phidget22.DeviceID import DeviceID
from Phidget22.Devices.TemperatureSensor import TemperatureSensor as PhidgetTemperatureSensor
from Phidget22.Devices.HumiditySensor import HumiditySensor as PhidgetHumiditySensor
from Phidget22.Devices.PressureSensor import PressureSensor as PhidgetPressureSensor
from Phidget22.Devices.VoltageRatioInput import VoltageRatioInput # @UnusedWildImport
from Phidget22.Devices.VoltageInput import VoltageInput # @UnusedWildImport
from Phidget22.Devices.DigitalInput import DigitalInput # @UnusedWildImport
from Phidget22.Devices.DigitalOutput import DigitalOutput # @UnusedWildImport
from Phidget22.Devices.VoltageOutput import VoltageOutput, VoltageOutputRange # @UnusedWildImport
from Phidget22.Devices.RCServo import RCServo # @UnusedWildImport
from Phidget22.Devices.Stepper import Stepper # @UnusedWildImport
from Phidget22.Devices.CurrentInput import CurrentInput # @UnusedWildImport
from Phidget22.Devices.FrequencyCounter import FrequencyCounter # @UnusedWildImport
from Phidget22.Devices.DCMotor import DCMotor # @UnusedWildImport
from Phidget22.Devices.BLDCMotor import BLDCMotor # @UnusedWildImport
from Phidget22.PhidgetException import PhidgetException

from yoctopuce.yocto_api import YAPI, YRefParam

from artisanlib.util import cmd2str, RoRfromCtoFstrict, fromCtoFstrict, fromFtoCstrict, hex2int, str2cmd
from artisanlib.styles import line_edit_style

_log: Final[logging.Logger] = logging.getLogger(__name__)


# maps Artisan thermocouple types (order as listed in the menu; see phidget1048_types) to Phidget thermocouple types
# 1 => k-type (default)
# 2 => j-type
# 3 => e-type
# 4 => t-type
def PHIDGET_THERMOCOUPLE_TYPE(tp:int) -> 'ThermocoupleType':
    from Phidget22.ThermocoupleType import ThermocoupleType
    if tp == 2:
        return ThermocoupleType.THERMOCOUPLE_TYPE_J
    if tp == 3:
        return ThermocoupleType.THERMOCOUPLE_TYPE_E
    if tp == 4:
        return ThermocoupleType.THERMOCOUPLE_TYPE_T
    return ThermocoupleType.THERMOCOUPLE_TYPE_K

# maps Artisan RTD wire setups (order as listed in the menu; see phidget1200_wireValues) to Phdiget wire setups
# 0 => 2-wire (default)
# 2 => 3-wire
# 3 => 4-wire
def PHIDGET_RTD_WIRE(tp:int) -> 'RTDWireSetup':
    from Phidget22.RTDWireSetup import RTDWireSetup
    if tp == 1:
        return RTDWireSetup.RTD_WIRE_SETUP_3WIRE
    if tp == 2:
        return RTDWireSetup.RTD_WIRE_SETUP_4WIRE
    return RTDWireSetup.RTD_WIRE_SETUP_2WIRE

# maps Artisan RTD types (order as listed in the menu; see phidget1200_formulaValues) to Phdiget RTD types
# 0 => PT100 3850 (default)
# 2 => PT100 3920
# 3 => PT1000 3850
# 4 => PT1000 3920
def PHIDGET_RTD_TYPE(tp:int) -> 'RTDType':
    from Phidget22.RTDType import RTDType
    if tp == 1:
        return RTDType.RTD_TYPE_PT100_3920
    if tp == 2:
        return RTDType.RTD_TYPE_PT1000_3850
    if tp == 3:
        return RTDType.RTD_TYPE_PT1000_3920
    return RTDType.RTD_TYPE_PT100_3850

# maps Artisan gain values (see phidget1046_gainValues) to Phidgets gain values
# defaults to no gain (BRIDGE_GAIN_1)
# not supported:
#   2x Amplification => BRIDGE_GAIN_2
#   4x Amplification => BRIDGE_GAIN_4
def PHIDGET_GAIN_VALUE(gv:int) -> 'BridgeGain':
    from Phidget22.BridgeGain import BridgeGain as BG # @UnusedImport
    if gv == 2:
        return BG.BRIDGE_GAIN_8 # 8x Amplification
    if gv == 3:
        return BG.BRIDGE_GAIN_16 # 16x Amplification
    if gv == 4:
        return BG.BRIDGE_GAIN_32 # 32x Amplification
    if gv == 5:
        return BG.BRIDGE_GAIN_64 # 64x Amplification
    if gv == 6:
        return BG.BRIDGE_GAIN_128 # 128x Amplification
    return BG.BRIDGE_GAIN_1 # no gain

class YoctoThread(threading.Thread):
    def __init__(self) -> None:
        self._stopevent = threading.Event()
        threading.Thread.__init__(self)

    @override
    def run(self) -> None:
        errmsg = YRefParam()
        while not self._stopevent.is_set():
            YAPI.UpdateDeviceList(errmsg)  # traps plug/unplug events
            YAPI.Sleep(500, errmsg)  # traps others events

    @override
    def join(self, timeout:float|None = None) -> None:
        self._stopevent.set()
        threading.Thread.join(self, timeout)

#########################################################################
#############  NONE DEVICE DIALOG #######################################
#########################################################################

#inputs temperature
class nonedevDlg(QDialog):

    __slots__ = ['etEdit','btEdit','ETbox','okButton','cancelButton'] # save some memory by using slots

    def __init__(self, parent:QWidget, aw:'ApplicationWindow') -> None:
        super().__init__(parent)

        self.aw = aw

        self.setWindowTitle(QApplication.translate('Form Caption','Manual Temperature Logger'))
        if len(self.aw.qmc.timex):
            if self.aw.qmc.manuallogETflag:
                etval = str(round(aw.qmc.temp1[-1]))
            else:
                etval = '0'
            btval = str(round(aw.qmc.temp2[-1]))
        else:
            etval = '0'
            btval = '0'
        self.etEdit = QLineEdit(etval)
        self.etEdit.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        btlabel = QLabel(QApplication.translate('Label', 'BT'))
        self.btEdit = QLineEdit(btval)
        self.btEdit.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        self.etEdit.setValidator(QIntValidator(0, 1000, self.etEdit))
        self.btEdit.setValidator(QIntValidator(0, 1000, self.btEdit))
        self.btEdit.setFocus()
        self.ETbox = QCheckBox(QApplication.translate('CheckBox','ET'))
        self.ETbox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if self.aw.qmc.manuallogETflag:
            self.ETbox.setChecked(True)
            self.etEdit.selectAll()
        else:
            self.ETbox.setChecked(False)
            self.etEdit.setVisible(False)
            self.btEdit.selectAll()
        self.ETbox.stateChanged.connect(self.changemanuallogETflag)
        self.okButton = QPushButton(QApplication.translate('Button','OK'))
        self.cancelButton = QPushButton(QApplication.translate('Button','Cancel'))
        self.cancelButton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.okButton.clicked.connect(self.accept)
        self.cancelButton.clicked.connect(self.reject)
        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.cancelButton)
        buttonLayout.addWidget(self.okButton)
        grid = QGridLayout()
        grid.addWidget(self.ETbox,0,0)
        grid.addWidget(self.etEdit,0,1)
        grid.addWidget(btlabel,1,0)
        grid.addWidget(self.btEdit,1,1)
        mainLayout = QVBoxLayout()
        mainLayout.addLayout(grid)
        mainLayout.addStretch()
        mainLayout.addLayout(buttonLayout)
        self.setLayout(mainLayout)

    @pyqtSlot(int)
    def changemanuallogETflag(self, _:int) -> None:
        if self.ETbox.isChecked():
            self.aw.qmc.manuallogETflag = 1
            self.etEdit.setVisible(True)
            self.etEdit.setFocus()
        else:
            self.aw.qmc.manuallogETflag = 0
            self.etEdit.setVisible(False)
            self.btEdit.setFocus()


###########################################################################################
##################### SERIAL PORT #########################################################
###########################################################################################

class serialport:
    """ this class handles the communications with all the devices"""

    __slots__ = ['aw', 'platf', 'default_comport', 'comport','baudrate','bytesize','parity','stopbits','timeout','SP','COMsemaphore', \
        'PhidgetTemperatureSensor','Phidget1048values','Phidget1048lastvalues','Phidget1048semaphores',\
        'PhidgetIRSensor','PhidgetIRSensorIC','Phidget1045values','Phidget1045lastvalue','Phidget1045tempIRavg',\
        'Phidget1045semaphore','PhidgetBridgeSensor','Phidget1046values','Phidget1046lastvalues','Phidget1046semaphores',\
        'PhidgetIO','PhidgetIOvalues','PhidgetIOlastvalues','PhidgetIOsemaphores','PhidgetDigitalOut',\
        'PhidgetDigitalOutLastPWM','PhidgetDigitalOutLastToggle','PhidgetDigitalOutHub','PhidgetDigitalOutLastPWMhub',\
        'PhidgetDigitalOutLastToggleHub','PhidgetAnalogOut','PhidgetDCMotor','PhidgetRCServo','PhidgetStepperMotor',\
        'YOCTOlibImported','YOCTOsensor','YOCTOchan1','YOCTOchan2','YOCTOtempIRavg','YOCTOvalues','YOCTOlastvalues','YOCTOsemaphores',\
        'YOCTOthread','YOCTOvoltageOutputs','YOCTOcurrentOutputs','YOCTOrelays','YOCTOservos','YOCTOpwmOutputs','HH506RAid','MS6514PrevTemp1','MS6514PrevTemp2','DT301PrevTemp','EXTECH755PrevTemp',\
        'controlETpid','readBTpid','useModbusPort','showFujiLCDs','arduinoETChannel','arduinoBTChannel','arduinoATChannel',\
        'ArduinoIsInitialized','ArduinoFILT','HH806Winitflag','R1','devicefunctionlist','externalprogram',\
        'externaloutprogram','externaloutprogramFlag','PhidgetHUMtemp','PhidgetHUMhum','PhidgetPREpre','TMP1000temp', 'colorTrackSerial', 'colorTrackBT',
        'CM_reference_timeb', 'CM_ET_readings_count', 'CM_BT_readings_count', 'CM_ET_sum_of_squared_differences', 'CM_BT_sum_of_squared_differences',
        'shinko_instrument_number', 'shinko_pv_divider', 'shinko_timer_sync', 'shinko_timer_last_state',
        'shinko_timer_on_event', 'shinko_timer_off_event', 'shinko_timer_auto_start', 'shinko_timer_auto_stop' ]

    def __init__(self, aw:'ApplicationWindow') -> None:

        self.aw = aw

        self.platf = platform.system()

        #default initial settings. They are changed by settingsload() at initiation of program according to the device chosen
        self.default_comport:Final[str] = 'COM4'
        self.comport:str = self.default_comport      #NOTE: this string should not be translated. It is an argument for lib Pyserial
        self.baudrate:int = 9600
        self.bytesize:int = 8
        self.parity:str = 'O'
        self.stopbits:int = 1
        self.timeout:float = 0.4
        self.shinko_instrument_number:int = 0
        self.shinko_pv_divider:int = 10
        self.shinko_timer_sync:bool = False
        self.shinko_timer_last_state:bool|None = None
        self.shinko_timer_on_event:str = 'CHARGE'
        self.shinko_timer_off_event:str = 'DROP'
        self.shinko_timer_auto_start:bool = True
        self.shinko_timer_auto_stop:bool = True
        #serial port for ET/BT
        import serial  # @UnusedImport
        self.SP:serial.Serial = serial.Serial()
        #used only in devices that also control the roaster like PIDs or Arduino (possible to receive asynchrous commands from GUI commands and thread sample()).
        self.COMsemaphore:QSemaphore = QSemaphore(1)
        ##### SPECIAL METER FLAGS ########
        #stores the Phidget 1048 TemperatureSensor object (None if not initialized)
        self.PhidgetTemperatureSensor:list[PhidgetTemperatureSensor]|None = None # either None or a list containing one PhidgetTemperatureSensor() object per channel
        self.Phidget1048values:list[list[tuple[float,float]]] = [[],[],[],[]] # the values for each of the 4 channels as (value, time) tuples gathered by registered change triggers in the last period
        self.Phidget1048lastvalues:list[float] = [-1.0]*4 # the last async values returned
        self.Phidget1048semaphores:list[QSemaphore] = [QSemaphore(1),QSemaphore(1),QSemaphore(1),QSemaphore(1)] # semaphores protecting the access to self.Phidget1048values per channel
        # list of (serial,port) tuples filled on attaching the corresponding main device and consumed on attaching the other channel pairs
        #stores the Phidget 1045 TemperatureSensor object (None if not initialized)
        self.PhidgetIRSensor:PhidgetTemperatureSensor|None = None
        self.PhidgetIRSensorIC:PhidgetTemperatureSensor|None = None
        self.Phidget1045values:list[tuple[float, float]] = [] # async values of the one channel
        self.Phidget1045lastvalue:float = -1
        self.Phidget1045tempIRavg:float|None = None
        self.Phidget1045semaphore:QSemaphore = QSemaphore(1) # semaphore protecting the access to self.Phidget1045values per channel
        #stores the Phidget BridgeSensor object (None if not initialized)
        self.PhidgetBridgeSensor:list[VoltageRatioInput]|None = None
        self.Phidget1046values:list[list[tuple[float,float]]] = [[],[],[],[]] # the values for each of the 4 channels, as (value, time) tuples, gathered by registered change triggers in the last period
        self.Phidget1046lastvalues:list[float] = [-1.0]*4 # the last async values returned
        self.Phidget1046semaphores:list[QSemaphore] = [QSemaphore(1),QSemaphore(1),QSemaphore(1),QSemaphore(1)] # semaphores protecting the access to self.Phidget1046values per channel
        #stores the Phidget IO object (None if not initialized)
        self.PhidgetIO:list[DigitalInput|VoltageInput|VoltageRatioInput|FrequencyCounter|CurrentInput]|None = None
        self.PhidgetIOvalues:list[list[tuple[float,float]]] = [[], [], [], [], [], [], [], []] # the values gathered by registered change triggers for channel 0 - 8
        self.PhidgetIOlastvalues:list[float] = [-1.0]*8 # the values gathered by registered change triggers
        self.PhidgetIOsemaphores:list[QSemaphore] = [QSemaphore(1),QSemaphore(1),QSemaphore(1),QSemaphore(1)] # semaphores protecting the access to self.Phidget1048values per channel
        #stores the Phidget Digital Output PMW objects (None if not initialized)
        self.PhidgetDigitalOut:dict[str|None, list[Phidget]] = {} # a dict associating out serials with lists of channels
        self.PhidgetDigitalOutLastPWM:dict[str|None, list[float]] = {} # a dict associating out serials with the list of last PWMs per channel
        self.PhidgetDigitalOutLastToggle:dict[str|None, list[float|None]] = {} # a dict associating out serials with the list of last 'PWM'-toggles per channel; if not None, channel was last toggled OFF and the value indicates that lastPWM on switching OFF
        self.PhidgetDigitalOutHub:dict[str|None, list[Phidget]] = {} # a dict associating hub serials with lists of channels
        self.PhidgetDigitalOutLastPWMhub:dict[str|None, list[float]] = {} # a dict associating hub serials with the list of last PWMs per port of the hub
        self.PhidgetDigitalOutLastToggleHub:dict[str|None, list[float|None]] = {} # a dict associating hub serials with the list of last toggles per port of the hub; if not None, channel was last toggled OFF and the value indicates that lastPWM on switching OFF
        #store the Phidget Analog Output objects
        self.PhidgetAnalogOut:dict[str|None, list[Phidget]] = {} # a dict associating serials with lists of channels
        #store the servo objects
        self.PhidgetRCServo:dict[str|None, list[Phidget]] = {} # a dict associating serials with lists of channels
        #store the Phidget StepperMotor objects
        self.PhidgetStepperMotor:dict[str|None, list[Phidget]] = {} # a dict associating serials with lists of channels
        #store the Phidget DCMotor objects
        self.PhidgetDCMotor:dict[str|None, list[Phidget]] = {} # a dict associating serials with lists of channels
        # Phidget Ambient Sensor Channels
        self.PhidgetHUMtemp:PhidgetTemperatureSensor|None = None
        self.PhidgetHUMhum:PhidgetHumiditySensor|None = None
        self.PhidgetPREpre:PhidgetPressureSensor|None = None
        self.TMP1000temp:PhidgetTemperatureSensor|None = None
        #Yoctopuce channels
        self.YOCTOlibImported:bool = False # ensure that the YOCTOlib is only imported once
        self.YOCTOsensor:YSensor|None = None # type:ignore[no-any-unimported]
        self.YOCTOchan1:YSensor|None = None  # type:ignore[no-any-unimported]
        self.YOCTOchan2:YSensor|None = None  # type:ignore[no-any-unimported]
        self.YOCTOtempIRavg:float|None = None # averages IR module temperature channel to eliminate noise

        self.YOCTOvalues:list[list[tuple[float,float]]] = [[],[]] # the values for each of the 2 channels gathered by registered change triggers in the last period
        self.YOCTOlastvalues:list[float] = [-1.0]*2 # the last async values returned
        self.YOCTOsemaphores:list[QSemaphore] = [QSemaphore(1),QSemaphore(1)] # semaphores protecting the access to YOCTO per channel
        self.YOCTOthread:YoctoThread|None = None

        self.YOCTOvoltageOutputs:list[YVoltageOutput] = [] # type:ignore[no-any-unimported]
        self.YOCTOcurrentOutputs:list[YCurrentLoopOutput] = [] # type:ignore[no-any-unimported]
        self.YOCTOrelays:list[YRelay] = [] # type:ignore[no-any-unimported]
        self.YOCTOservos:list[YServo] = [] # type:ignore[no-any-unimported]
        self.YOCTOpwmOutputs:list[YPwmOutput] = [] # type:ignore[no-any-unimported]

        self.colorTrackSerial:ColorTrack|None = None
        self.colorTrackBT:ColorTrackBLE|None = None

        self.CM_reference_timeb:float|None = None # set on adding first reading to detect updated horizontal background profile alignment which resets calculation
        self.CM_ET_readings_count:int = 0
        self.CM_BT_readings_count:int = 0
        self.CM_ET_sum_of_squared_differences:float = 0
        self.CM_BT_sum_of_squared_differences:float = 0

        #stores the _id of the meter HH506RA as a string
        self.HH506RAid:str = 'X'
        #MS6514 variables
        self.MS6514PrevTemp1:float = -1
        self.MS6514PrevTemp2:float = -1
        #DT301 variable
        self.DT301PrevTemp:float = -1
        #EXPTECH755 variable
        self.EXTECH755PrevTemp:float = -1
        #select PID type that controls the roaster.
        # Reads/Controls ET
        self.controlETpid:list[int] = [0,1]        # index 0: type of pid: 0 = FujiPXG, 1 = FujiPXR3, 2 = DTA, 3 = not used, 4 = PXF
#                                                  # index 1: RS485 unitID: Can be changed in device menu.
        # Reads BT
        self.readBTpid:list[int] = [1,2]           # index 0: type of pid: 0 = FujiPXG, 1 = FujiPXR3, 2 = None, 3 = DTA, 4 = PXF
#                                                  # index 1: RS485 unitID. Can be changed in device menu.
        # Reuse Modbus-meter port
        self.useModbusPort:bool = False
        self.showFujiLCDs:bool = True
        #Initialization for ARDUINO and TC4 meter
        self.arduinoETChannel:str = '1'
        self.arduinoBTChannel:str = '2'
        self.arduinoATChannel = 'None' # the channel the Ambient Temperature of the Arduino TC4 is reported as (this value will overwrite the corresponding real channel)
        self.ArduinoIsInitialized = 0
        self.ArduinoFILT = [70,70,70,70] # Arduino Filter settings per channel in %
        self.HH806Winitflag = 0
        self.R1:AillioR1|AillioR2|None = None
        #list of functions calls to read temperature for devices.
        # device 0 (with index 0 below) is Fuji Pid
        # device 1 (with index 1 below) is Omega HH806
        # device 2 (with index 2 below) is omega HH506
        # etc
        # ADD DEVICE: to add a device you have to modify several places. Search for the tag "ADD DEVICE:" in the code (canvas.py, comm.py, devices.py)
        # - add to self.devicefunctionlist
        self.devicefunctionlist:list[Callable[..., tuple[float,float,float]]] = [
                                   self.fujitemperature,    #0
                                   self.HH806AU,            #1
                                   self.HH506RA,            #2
                                   self.CENTER309,          #3
                                   self.CENTER306,          #4
                                   self.CENTER305,          #5
                                   self.CENTER304,          #6
                                   self.CENTER303,          #7
                                   self.CENTER302,          #8
                                   self.CENTER301,          #9
                                   self.CENTER300,          #10
                                   self.VOLTCRAFTK204,      #11
                                   self.VOLTCRAFTK202,      #12
                                   self.VOLTCRAFT300K,      #13
                                   self.VOLTCRAFT302KJ,     #14
                                   self.EXTECH421509,       #15
                                   self.HH802U,             #16
                                   self.HH309,              #17
                                   self.NONE,               #18
                                   self.ARDUINOTC4,         #19
                                   self.TEVA18B,            #20
                                   self.CENTER309_34,       #21
                                   self.piddutycycle,       #22
                                   self.HHM28,              #23
                                   self.K204_34,            #24
                                   self.virtual,            #25
                                   self.DTAtemperature,     #26
                                   self.callprogram,        #27
                                   self.ARDUINOTC4_34,      #28
                                   self.MODBUS,             #29
                                   self.VOLTCRAFTK201,      #30
                                   self.AmprobeTMD56,       #31
                                   self.ARDUINOTC4_56,      #32
                                   self.MODBUS_34,          #33
                                   self.PHIDGET1048,        #34
                                   self.PHIDGET1048_34,     #35
                                   self.PHIDGET1048_AT,     #36
                                   self.PHIDGET1046,        #37
                                   self.PHIDGET1046_34,     #38
                                   self.MastechMS6514,      #39
                                   self.PHIDGET1018,        #40
                                   self.PHIDGET1018_34,     #41
                                   self.PHIDGET1018_56,     #42
                                   self.PHIDGET1018_78,     #43
                                   self.ARDUINOTC4_78,      #44
                                   self.YOCTO_thermo,       #45
                                   self.YOCTO_pt100,        #46
                                   self.PHIDGET1045,        #47
                                   self.callprogram_34,     #48
                                   self.callprogram_56,     #49
                                   self.DUMMY,              #50
                                   self.CENTER304_34,       #51
                                   self.PHIDGET1051,        #52
                                   self.HOTTOP_BTET,        #53
                                   self.HOTTOP_HF,          #54
                                   self.MODBUS_56,          #55
                                   self.DT301,              #56
                                   self.EXTECH755,          #57
                                   self.PHIDGET_TMP1101,    #58
                                   self.PHIDGET_TMP1101_34, #59
                                   self.PHIDGET_TMP1101_AT, #60
                                   self.PHIDGET_TMP1100,    #61
                                   self.PHIDGET1011,        #62
                                   self.PHIDGET_HUB0000,    #63
                                   self.PHIDGET_HUB0000_34, #64
                                   self.PHIDGET_HUB0000_56, #65
                                   self.HH806W,             #66
                                   self.VOLTCRAFTPL125T2,   #67
                                   self.PHIDGET_TMP1200,    #68
                                   self.PHIDGET1018_D,        #69
                                   self.PHIDGET1018_D_34,     #70
                                   self.PHIDGET1018_D_56,     #71
                                   self.PHIDGET1018_D_78,     #72
                                   self.PHIDGET1011_D,        #73
                                   self.PHIDGET_HUB0000_D,    #74
                                   self.PHIDGET_HUB0000_D_34, #75
                                   self.PHIDGET_HUB0000_D_56, #76
                                   self.VOLTCRAFTPL125T4,     #77
                                   self.VOLTCRAFTPL125T4_34,  #78
                                   self.S7,                   #79
                                   self.S7_34,                #80
                                   self.S7_56,                #81
                                   self.S7_78,                #82
                                   self.R1_DTBT,              #83
                                   self.R1_HF,                #84
                                   self.R1_DRUM_BTROR,        #85
                                   self.R1_EXIT_TEMP_VOLT,    #86
                                   self.R1_RPM_STATE,         #87
                                   self.callprogram_78,       #88
                                   self.callprogram_910,      #89
                                   self.slider_01,            #90
                                   self.slider_23,            #91
                                   self.DUMMY,                #92 # was: self.probat_middleware
                                   self.DUMMY,                #93 # was: self.probat_middleware_burner_drum
                                   self.DUMMY,                #94 # was: self.probat_middleware_fan_pressure
                                   self.PHIDGET_DAQ1400_CURRENT,   #95
                                   self.PHIDGET_DAQ1400_FREQUENCY, #96
                                   self.PHIDGET_DAQ1400_DIGITAL,   #97
                                   self.PHIDGET_DAQ1400_VOLTAGE,   #98
                                   self.R1_BTIBTS,            # 99
                                   self.YOCTO_IR,             #100
                                   self.BEHMOR_BTET,          #101
                                   self.BEHMOR_34,            #102
                                   self.VICTOR86B,            #103
                                   self.BEHMOR_56,            #104
                                   self.BEHMOR_78,            #105
                                   self.PHIDGET_HUB0000_0,    #106
                                   self.PHIDGET_HUB0000_D_0,  #107
                                   self.Yocto_4_20mA_Rx,      #108
                                   self.MODBUS_78,            #109
                                   self.S7_910,               #110
                                   self.WS,     # self.probat_sample,        #111
                                   self.WS_34,  # self.probat_sample_heater_air,    #112
                                   self.WS_56,  # self.probat_sample_drum_pressure, #113
                                   self.PHIDGET_TMP1200_2,    #114
                                   self.HB_BTET,              #115
                                   self.HB_DTIT,              #116
                                   self.HB_AT,                #117
                                   self.WS_78,  # self.probat_sample_inlet_ambient, # 118
                                   self.WS_910,  # self.probat_sample_cooling # 119
                                   self.Yocto_0_10V_Rx,       #120
                                   self.Yocto_milliVolt_Rx,   #121
                                   self.Yocto_Serial,         #122
                                   self.PHIDGET_VCP1000,      #123 Phidget VCP1000
                                   self.PHIDGET_VCP1001,      #124 Phidget VCP1001
                                   self.PHIDGET_VCP1002,      #125 Phidget VCP1002
                                   self.ARC_BTET,             #126
                                   self.ARC_METIT,            #127
                                   self.HB_AT,                #128 # labeled "ARC AT"
                                   self.Yocto_Power,          #129
                                   self.Yocto_Energy,         #130
                                   self.Yocto_Voltage,        #131
                                   self.Yocto_Current,        #132
                                   self.Yocto_Sensor,         #133
                                   self.Santoker_BTET,        #134
                                   self.Santoker_PF,          #135
                                   self.Santoker_D,           #136
                                   self.PHIDGET_DAQ1500,      #137
                                   self.Kaleido_BTET,         #138
                                   self.Kaleido_SVAT,         #139
                                   self.Kaleido_DrumAH,       #140
                                   self.Kaleido_HeaterFan,    #141
                                   self.Ikawa,                #142
                                   self.Ikawa_SetRpm,         #143
                                   self.Ikawa_HeaterFan,      #144
                                   self.Ikawa_State,          #145
                                   self.PHIDGET_DAQ1000_01,   #146
                                   self.PHIDGET_DAQ1000_23,   #147
                                   self.PHIDGET_DAQ1000_45,   #148
                                   self.PHIDGET_DAQ1000_67,   #149
                                   self.MODBUS_910,           #150
                                   self.S7_1112,              #151
                                   self.PHIDGET_DAQ1200_01,   #152
                                   self.PHIDGET_DAQ1200_23,   #153
                                   self.PHIDGET_DAQ1300_01,   #154
                                   self.PHIDGET_DAQ1300_23,   #155
                                   self.PHIDGET_DAQ1301_01,   #156
                                   self.PHIDGET_DAQ1301_23,   #157
                                   self.PHIDGET_DAQ1301_45,   #158
                                   self.PHIDGET_DAQ1301_67,   #159
                                   self.Ikawa_MROR,           #160
                                   self.HH309_34,             #161
                                   self.Digi_Sense_20250_07,  #162
                                   self.Extech42570,          #163
                                   self.Mugma_BTET,           #164
                                   self.Mugma_HeaterFan,      #165
                                   self.Mugma_HeaterCatalyzer, #166
                                   self.Mugma_SV,             #167
                                   self.PHIDGET_TMP1202,      #168
                                   self.PHIDGET_TMP1202_2,    #169
                                   self.ColorTrackSerial,     #170
                                   self.SantokerR_BTET,       #171
                                   self.Santoker_IB,          #172
                                   self.Santoker_RR,          #173
                                   self.ColorTrackBT,         #174
                                   self.BlueDOT_BTET,         #175
                                   self.R2_BTIBTS,            #176
                                   self.pidPtermIterm,        #177
                                   self.pidDtermError,        #178
                                   self.Shelly3EMPro_EnergyReturn,              #179
                                   self.ShellyPlusPlug_EnergyTotalLastMinute,   #180
                                   self.Shelly3EMPro_ActivePower_ApparentPower, #181
                                   self.ShellyPlusPlug_Power_Temperature,       #182
                                   self.ShellyPlusPlug_Voltage_Current,         #183
                                   self.TASI_TA612C,          #184
                                   self.TASI_TA612C_34,       #185
                                   self.CM_ETBT,              #186
                                   self.RoastSeeNEXT_AGTRON_CRACK,   #187
                                   self.RoastSeeNEXT_RoR_FoR,        #188
                                   self.RoastSeeNEXT_Distance_Time,  #189
                                   self.RoastSeeNEXT_Yello,          #190
                                   self.Phidget_TMP1000,             #191
                                   self.Phidget_HUM1000_HumTemp,     #192
                                   self.Phidget_PRE1000,             #193
                                   self.Yocto_Meteo_HumTemp,         #194
                                   self.Yocto_Meteo_Pressure,        #195
                                   self.Orbiter_BTET,                #196
                                   self.Orbiter_ITDT,                #197
                                   self.Orbiter_Sound_Drum,          #198
                                   self.Orbiter_Damper_Heater,       #199
                                   self.Orbiter_Air_RoR,             #200
                                   self.MQTT_12,                     #201
                                   self.MQTT_34,                     #202
                                   self.MQTT_56,                     #203
                                   self.MQTT_78,                     #204
                                   self.MQTT_910,                    #205
                                   self.MQTT_1112,                   #206
                                   self.MODBUS_1112,                 #207
                                   self.Santoker_XY,                 #208
                                   self.SR900,                       #209
                                   self.SR900_HeaterFan,             #210
                                   self.SR900_State,                 #211
                                   self.SHINKO_ACS13A,              #212
                                   ]
        #string with the name of the program for device #27
        self.externalprogram:str = 'test.py'
        self.externaloutprogram:str = 'out.py' # this program is called with arguments <ET>,<BT>,<ETB>,<BTB> values on each sampling
        self.externaloutprogramFlag:bool = False # if true the externaloutprogram will be called on each sample()

#####################  FUNCTIONS  ############################
    ######### functions used by Fuji PIDs
    # returns command binstring on success as returned from device or b'0' on failure
    def sendFUJIcommand(self, binstring:bytes, nbytes:int) -> bytes:
        _log.debug('sendFUJIcommand(%s,%s)',binstring,nbytes)
        r = b''
        try:
            ###  lock resources ##
            self.COMsemaphore.acquire(1)
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(binstring)
                r = self.SP.read(nbytes)
                #serTX.close()
                libtime.sleep(0.035)                     #this guarantees a minimum of 35 milliseconds between readings (for all Fujis)
                lenstring = len(r)
                if lenstring:
                    # CHECK FOR RECEIVED ERROR CODES
                    if r[1] == 128:
                        if r[2] == 1:
                            errorcode = QApplication.translate('Error Message','F80h Error') + ' 1: A nonexistent function code was specified. Please check the function code.'
                            errorcode += (QApplication.translate('Error Message','Exception:') + ' SendFUJIcommand() 1: Illegal Function in unit {0}').format(binstring[0])
                            self.aw.qmc.adderror(errorcode)
                        if r[2] == 2:
                            errorcode = QApplication.translate('Error Message','F80h Error') + ' 2: Faulty address for coil or resistor: The specified relative address for the coil number or resistor\n number cannot be used by the specified function code.'
                            errorcode += (QApplication.translate('Error Message','Exception:') + ' SendFUJIcommand() 2 Illegal Address for unit {0}').format(binstring[0])
                            self.aw.qmc.adderror(errorcode)
                        if r[2] == 3:
                            errorcode = QApplication.translate('Error Message','F80h Error') + ' 3: Faulty coil or resistor number: The specified number is too large and specifies a range that does not contain\n coil numbers or resistor numbers.'
                            errorcode += (QApplication.translate('Error Message','Exception:') + ' SendFUJIcommand() 3 Illegal Data Value for unit {0}').format(binstring[0])
                            self.aw.qmc.adderror(errorcode)
                        return r
                    #Check crc16
                    crcRx =  hex2int(r[-1],r[-2])
                    crcCal1 = self.aw.fujipid.fujiCrc16(r[:-2])
                    if crcCal1 == crcRx:
                        return r           #OK. Return r after it has been checked for errors
                    self.aw.qmc.adderror(QApplication.translate('Error Message','CRC16 data corruption ERROR. TX does not match RX. Check wiring'))
                    return b'0'
                self.aw.qmc.adderror(QApplication.translate('Error Message','No RX data received'))
                return b'0'
            return b'0'
        except Exception: # pylint: disable=broad-except
            timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
            error = QApplication.translate('Error Message','Serial Exception:') + ' ser.sendFUJIcommand()'
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror(timez + ' ' + error,getattr(exc_tb, 'tb_lineno', '?'))
            return b'0'
        finally:
            if self.COMsemaphore.available() < 1:
                self.COMsemaphore.release(1)
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('Fuji: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(binstring)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    #finds time, ET and BT when using Fuji PID. Updates sv (set value) LCD. Finds power duty cycle
    def fujitemperature(self) -> tuple[float,float,float]:
        #update ET SV LCD 6
        #get time of temperature reading in seconds from start; .elapsed() returns milliseconds
        tx = self.aw.qmc.timeclock.elapsedMilli()
        self.aw.qmc.currentpidsv = self.aw.fujipid.readcurrentsv()
        t1:float
        t2:float
        # get the temperature for ET. self.aw.fujipid.gettemperature(unitID)
        t1r = self.aw.fujipid.gettemperature(self.controlETpid[0],self.controlETpid[1])
        #Need to divide by 10 because using 1 decimal point in Fuji (ie. received 843 = 84.3)
        t1 = -1 if t1r is None else t1r / 10.0
        #if Fuji for BT is not None (0= PXG, 1 = PXR, 2 = None 3 = DTA)
        if self.readBTpid[0] < 2 or self.readBTpid[0] == 4:
            t2r = self.aw.fujipid.gettemperature(self.readBTpid[0],self.readBTpid[1])
            t2 = -1 if t2r is None else t2r / 10.0
        elif self.readBTpid[0] == 3:
            ### arguments to create command to READ TEMPERATURE
            unitID = self.readBTpid[1]
            function = 3
            address = str(self.aw.dtapid.dtamem['pv'][1])  #index 1; ascii string
            ndata = 1
            ### create command
            command = self.aw.dtapid.message2send(unitID,function,address,ndata)
            t2 = self.sendDTAcommand(command)
        else:
            t2 = -1
        #get current duty cycle and update LCD 7
        try:
            self.aw.qmc.dutycycleTX = self.aw.qmc.timeclock.elapsedMilli()
            dc = self.aw.fujipid.readdutycycle()
            if dc != -1: # on wrong reading we just keep the previous one
                self.aw.qmc.dutycycle = max(0.0, min(100.0, dc))
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','') + ' fujitemperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
        return tx,t1,t2

    #especial function that collects extra duty cycle % and SV
    def piddutycycle(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.qmc.device == 0: # FUJI
            #return saved readings from device 0
            return self.aw.qmc.dutycycleTX, self.aw.qmc.dutycycle, self.aw.qmc.currentpidsv
        if not self.aw.pidcontrol.pidActive:
            self.aw.qmc.updateLargePIDLCDs(sv='', duty='')
            return self.aw.qmc.timeclock.elapsedMilli(),-1,-1
        lcdformat = ('%.1f' if self.aw.qmc.LCDdecimalplaces else '%.0f')
        duty:float|None
        if not self.aw.pidcontrol.externalPIDControl() and \
            (self.aw.qmc.device == 19 or self.aw.qmc.device in {29, 79}):
                # TC4 (19) or MODBUS/S7 (29/79) with Artisan Software PID
            duty = -1.0
            target = -1.0
            if self.aw.qmc.pid is not None:
                d = self.aw.qmc.pid.getDuty()
                if d is not None:
                    duty = d
                target = self.aw.qmc.pid.target
            self.aw.qmc.updateLargePIDLCDs(sv=lcdformat%target, duty=lcdformat%duty)
            return self.aw.qmc.timeclock.elapsedMilli(), duty, target
        sv = self.aw.pidcontrol.sv if self.aw.pidcontrol.sv is not None else -1
        if self.aw.qmc.device == 29: # external MODBUS PID
            duty = -1
        else: # internal software PID
            duty = (None if self.aw.qmc.pid is None else self.aw.qmc.pid.getDuty())
            duty = (-1.0 if duty is None else min(100.0, max(-100.0, duty)))
        self.aw.qmc.updateLargePIDLCDs(sv=lcdformat%sv, duty=lcdformat%duty)
        return tx, duty, sv

    def pidPtermIterm(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.qmc.pid is None:
            return tx, -1, -1
        return tx, self.aw.qmc.pid.getIterm(), self.aw.qmc.pid.getPterm()

    def pidDtermError(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.qmc.pid is None:
            return tx, -1, -1
        return tx, self.aw.qmc.pid.getError(), self.aw.qmc.pid.getDterm()

    def Shelly3EMPro_EnergyReturn(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        energy:float = -1
        energy_return:float = -1
        try:
            shelly_connect_timeout = 0.5
            shelly_read_timeout = 0.5
            import requests
            r = requests.get(f'http://{self.aw.shelly_3EMPro_host}/rpc/EMData.GetStatus?id=0',
                headers={'Content-Type': 'application/json'},
                timeout=(shelly_connect_timeout, shelly_read_timeout))
            r.raise_for_status()
            res = r.json()
            if 'total_act' in res:
                energy = float(res['total_act'])
            if 'total_act_ret' in res:
                energy_return = float(res['total_act_ret'])
        except Exception as e: # pylint: disable=broad-except
            _log.error(e)
        return tx, energy_return, energy

    # Power/S
    def Shelly3EMPro_ActivePower_ApparentPower(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        active_power:float = -1
        apparent_power_return:float = -1
        try:
            shelly_connect_timeout = 0.5
            shelly_read_timeout = 0.5
            import requests
            r = requests.get(f'http://{self.aw.shelly_3EMPro_host}/rpc/EM.GetStatus?id=0',
                headers={'Content-Type': 'application/json'},
                timeout=(shelly_connect_timeout, shelly_read_timeout))
            r.raise_for_status()
            res = r.json()
            if 'total_act_power' in res:
                active_power = float(res['total_act_power'])
            if 'total_aprt_power' in res:
                apparent_power_return = float(res['total_aprt_power'])
        except Exception as e: # pylint: disable=broad-except
            _log.error(e)
        return tx, apparent_power_return, active_power

    def updateShellyPlusPlug(self) -> None:
        self.aw.qmc.shellyPlusPlug_TX = self.aw.qmc.timeclock.elapsedMilli()
        self.aw.qmc.shellyPlusPlug_Total = -1.
        self.aw.qmc.shellyPlusPlug_Last = -1.
        self.aw.qmc.shellyPlusPlug_Power = -1.
        self.aw.qmc.shellyPlusPlug_Temp = -1.
        self.aw.qmc.shellyPlusPlug_Voltage = -1.
        self.aw.qmc.shellyPlusPlug_Current = -1.
        try:
            shelly_connect_timeout = 0.5
            shelly_read_timeout = 0.5
            import requests
            r = requests.get(f'http://{self.aw.shelly_PlusPlug_host}/rpc/Switch.GetStatus?id=0',
                headers={'Content-Type': 'application/json'},
                timeout=(shelly_connect_timeout, shelly_read_timeout))
            r.raise_for_status()
            res:dict[str,Any] = r.json()
            try:
                if 'aenergy' in res:
                    energy_res = res['aenergy']
                    if 'total' in energy_res:
                        self.aw.qmc.shellyPlusPlug_Total = float(energy_res['total'])
                    if 'by_minute' in energy_res:
                        by_minute_res = energy_res['by_minute']
                        if isinstance(by_minute_res, list) and len(by_minute_res)>0: # pyright:ignore[reportUnknownArgumentType]
                            self.aw.qmc.shellyPlusPlug_Last = float(by_minute_res[0]) # pyright:ignore[reportUnknownArgumentType]
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            try:
                if 'apower' in res:
                    self.aw.qmc.shellyPlusPlug_Power = res['apower']
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            try:
                if 'temperature' in res and res['temperature'] and 'tC' in res['temperature']:
                    self.aw.qmc.shellyPlusPlug_Temp = float(res['temperature']['tC'])
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            try:
                if 'voltage' in res:
                    self.aw.qmc.shellyPlusPlug_Voltage = res['voltage']
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            try:
                if 'current' in res:
                    self.aw.qmc.shellyPlusPlug_Current = res['current']
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
        except Exception as e: # pylint: disable=broad-except
            _log.error(e)

    # Energy/Last
    def ShellyPlusPlug_EnergyTotalLastMinute(self) -> tuple[float,float,float]:
        if -1 in {self.aw.qmc.shellyPlusPlug_Total, self.aw.qmc.shellyPlusPlug_Last}:
            self.updateShellyPlusPlug()
        total = self.aw.qmc.shellyPlusPlug_Total
        last = self.aw.qmc.shellyPlusPlug_Last
        self.aw.qmc.shellyPlusPlug_Total = -1
        self.aw.qmc.shellyPlusPlug_Last = -1
        return self.aw.qmc.shellyPlusPlug_TX, last, total

    # Power/Temp
    def ShellyPlusPlug_Power_Temperature(self) -> tuple[float,float,float]:
        if -1 in {self.aw.qmc.shellyPlusPlug_Temp, self.aw.qmc.shellyPlusPlug_Power}:
            self.updateShellyPlusPlug()
        power = self.aw.qmc.shellyPlusPlug_Power
        temp = self.aw.qmc.shellyPlusPlug_Temp
        self.aw.qmc.shellyPlusPlug_Power = -1
        self.aw.qmc.shellyPlusPlug_Temp = -1
        return self.aw.qmc.shellyPlusPlug_TX, temp, power

    # Power/Temp
    def ShellyPlusPlug_Voltage_Current(self) -> tuple[float,float,float]:
        if -1 in {self.aw.qmc.shellyPlusPlug_Voltage, self.aw.qmc.shellyPlusPlug_Current}:
            self.updateShellyPlusPlug()
        voltage = self.aw.qmc.shellyPlusPlug_Voltage
        current = self.aw.qmc.shellyPlusPlug_Current
        self.aw.qmc.shellyPlusPlug_Voltage = -1
        self.aw.qmc.shellyPlusPlug_Current = -1
        return self.aw.qmc.shellyPlusPlug_TX, current, voltage


    def DTAtemperature(self) -> tuple[float,float,float]:
        _log.debug('DTAtemperature')
        tx = self.aw.qmc.timeclock.elapsedMilli()
        ###########################################################
        ### create command
        command = self.aw.dtapid.message2send(self.controlETpid[1],3,str(self.aw.dtapid.dtamem['sv'][1]),1)
        #read sv
        self.aw.qmc.currentpidsv = self.sendDTAcommand(command)
        #update SV value
        self.aw.dtapid.dtamem['sv'][0] = self.aw.qmc.currentpidsv    #index 0
        #sv LCD is updated in qmc.updadegraphics()
        #give some time to rest
        libtime.sleep(.1)
        ##############################################################
        ### create command
        command = self.aw.dtapid.message2send(self.controlETpid[1],3,str(self.aw.dtapid.dtamem['pv'][1]),1)
        #read
        t1:float
        t2:float
        t1 = self.sendDTAcommand(command)
        #if Fuji for BT is not None (0= PXG, 1 = PXR, 2 = None 3 = DTA)
        if self.readBTpid[0] < 2:
            t2r = self.aw.fujipid.gettemperature(self.readBTpid[0],self.readBTpid[1])
            t2 = (-1 if t2r is None else t2r/10.)
        elif self.readBTpid[0] == 3:
            ### create command
            command = self.aw.dtapid.message2send(self.readBTpid[1],3,str(self.aw.dtapid.dtamem['pv'][1]),1)
            t2 = self.sendDTAcommand(command)
        else:
            t2 = self.aw.qmc.currentpidsv  #return
        ################################################################
        return tx,t1,t2

    def sendDTAcommand(self, command:str) -> float:
        _log.debug('sendDTAcommand(%s)',command)
        r = ''
        try:
            ###  lock resources ##
            self.COMsemaphore.acquire(1)
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                nrxbytes = 15
                #clear
                self.SP.reset_input_buffer()
                self.SP.reset_input_buffer()
                #SEND (tx)
                self.SP.write(str2cmd(command))
                #READ n bytes(rx)
                r = self.SP.read(nrxbytes).decode('utf-8')
##                command = ":010347000001B4"
##                r =       ":01030401900067"
                if len(r) == nrxbytes:
                    #READ and WRITE commands are different
                    #READ command
                    if command[4] == '3':
                        #CRCreceived = int(r[13:15],16)  #bytes 14&15
                        #CRCcalculated = self.aw.dtapid.DTACalcChecksum(r[1:11]) #bytes 1-10
                        #if CRCreceived == CRCcalculated:
                        return float(int(r[7:11], 16))*0.1    #convert ascii string from bytes 8-11 (4 bytes) to a float
                    return -1
##                        else:
##                            self.aw.qmc.adderror(QApplication.translate("Error Message","DTAtemperature(): Data corruption. Check wiring"))
##                            if len(self.aw.qmc.timex) > 2:
##                                return self.aw.qmc.temp1[-1]
##                            else:
##                                return 0.
                    #WRITE COMMAND. Under Test
##                    if command[4] == "4":
##                        #received  data is equal to sent command
##                        if r == command:
##                            self.aw.sendmessage("Write operation OK")
##                            return 1
##                        else:
##                            self.aw.sendmessage("Write operation BAD")
##                            return 0
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message','DTAcommand(): {0} bytes received but 15 needed').format(nbytes))
                if len(self.aw.qmc.timex) > 2:
                    return self.aw.qmc.temp1[-1]
                return -1
            return -1
        except Exception: # pylint: disable=broad-except
            error = QApplication.translate('Error Message','Serial Exception:') + ' ser.sendDTAcommand()'
            timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror(timez + ' ' + error,getattr(exc_tb, 'tb_lineno', '?'))
            return -1
        finally:
            if self.COMsemaphore.available() < 1:
                self.COMsemaphore.release(1)
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('Delta DTA: ' + settings + ' || Tx = ' + command + ' || Rx = ' + str(r))



    def callprogram(self) -> tuple[float,float,float]:
        import subprocess
        output = None
        try:
            tx = self.aw.qmc.timeclock.elapsedMilli()
            self.aw.qmc.program_tx = tx
#            output = os.popen(self.aw.ser.externalprogram,"r").readline()
            # we try to set the users standard environment, replacing the one pointing to the restrictive python build in Artisan
            my_env = self.aw.calc_env()

            # hide the console window on Windows
            startupinfo = None
            if self.platf == 'Windows':
                startupinfo = subprocess.STARTUPINFO() # type: ignore[unused-ignore,attr-defined]
                startupinfo.dwFlags = subprocess.CREATE_NEW_CONSOLE | subprocess.STARTF_USESHOWWINDOW # type: ignore[unused-ignore,attr-defined]
                startupinfo.wShowWindow = subprocess.SW_HIDE # type: ignore[unused-ignore,attr-defined]

            if self.platf == 'Windows':
                cmd_str = os.path.expanduser(self.aw.ser.externalprogram)
                p = subprocess.Popen(cmd_str,env=my_env,stdout=subprocess.PIPE,startupinfo=startupinfo,shell=True) # ylint: disable=consider-using-with
            else:
                p = subprocess.Popen([os.path.expanduser(c) for c in shlex.split(self.aw.ser.externalprogram)],env=my_env,stdout=subprocess.PIPE,startupinfo=startupinfo) # pylint: disable=consider-using-with
            output = p.communicate()[0].decode('UTF-8')

            if ',' in output:
                parts = output.split(',')
                if len(parts) > 2:
                    self.aw.qmc.program_t3 = float(parts[2].strip())
                    if len(parts) > 3:
                        self.aw.qmc.program_t4 = float(parts[3].strip())
                        if len(parts) > 4:
                            self.aw.qmc.program_t5 = float(parts[4].strip())
                            if len(parts) > 5:
                                self.aw.qmc.program_t6 = float(parts[5].strip())
                                if len(parts) > 6:
                                    self.aw.qmc.program_t7 = float(parts[6].strip())
                                    if len(parts) > 7:
                                        self.aw.qmc.program_t8 = float(parts[7].strip())
                                        if len(parts) > 8:
                                            self.aw.qmc.program_t9 = float(parts[8].strip())
                                            if len(parts) > 9:
                                                self.aw.qmc.program_t10 = float(parts[9].strip())
                return tx,float(parts[0].strip()),float(parts[1].strip())
            return tx,0.,float(output)
        except Exception as e: # pylint: disable=broad-except
            tx = self.aw.qmc.timeclock.elapsedMilli()
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message', 'Exception:') + ' callprogram(): {0} ').format(str(e)),getattr(exc_tb, 'tb_lineno', '?'))
            if output is not None:
                self.aw.qmc.adderror((QApplication.translate('Error Message', 'callprogram() received:') + ' {0} ').format(str(output)),getattr(exc_tb, 'tb_lineno', '?'))
            return tx,0.,0.

    def callprogram_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.program_tx
        t1 = self.aw.qmc.program_t3
        t2 = self.aw.qmc.program_t4
        return tx,t2,t1

    def callprogram_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.program_tx
        t1 = self.aw.qmc.program_t5
        t2 = self.aw.qmc.program_t6
        return tx,t2,t1

    def callprogram_78(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.program_tx
        t1 = self.aw.qmc.program_t7
        t2 = self.aw.qmc.program_t8
        return tx,t2,t1

    def callprogram_910(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.program_tx
        t1 = self.aw.qmc.program_t9
        t2 = self.aw.qmc.program_t10
        return tx,t2,t1

    def slider_01(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1 = self.aw.slider1.value()
        t2 = self.aw.slider2.value()
        return tx,t2,t1

    def slider_23(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1 = self.aw.slider3.value()
        t2 = self.aw.slider4.value()
        return tx,t2,t1

    def CM_ETBT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        try:
            if self.aw.qmc.backgroundprofile is not None and len(self.aw.qmc.timeB)>0: # a non-empty background profile is loaded
                # set CM reference timeb to first reading of the background profile, if any
                first_timeb:float = self.aw.qmc.timeB[0]
                t1 = -1.
                t2 = -1.
                # update counts and sum_of_squared_differences
                BTlimit = self.aw.qmc.phases[1]
                BT = (self.aw.qmc.temp2[-1] if len(self.aw.qmc.temp2)>0 else -1)
                if (BTlimit < BT and self.aw.qmc.timeindex[0] > -1 and
                        (self.CM_reference_timeb is None or self.CM_reference_timeb == first_timeb) and
                        (tx - self.aw.qmc.timex[self.aw.qmc.timeindex[0]] > 90) and
                        self.aw.qmc.timeindex[6] == 0):
                    # BT above DRY END as specified in Phased dialog, at least 1:30m after CHARGE and before DROP is registered
                    ET = (self.aw.qmc.temp1[-1] if len(self.aw.qmc.temp1)>0 else -1)
                    nowB = self.aw.qmc.backgroundtime2index(tx) # points to the last entry if tx > all elements in btimex (-1 if btime is empty!)
                    ETB = (self.aw.qmc.temp1B[nowB] if len(self.aw.qmc.temp1B)>nowB>-1 else -1)
                    BTB = (self.aw.qmc.temp2B[nowB] if len(self.aw.qmc.temp2B)>nowB>-1 else -1)
                    if ET > -1 and ETB > -1:
                        self.CM_ET_readings_count += 1
                        ET_squared_diff = (ET - ETB)**2
                        self.CM_ET_sum_of_squared_differences += ET_squared_diff
                    if BT > -1 and BTB > -1:
                        self.CM_BT_readings_count += 1
                        BT_squared_diff = (BT - BTB)**2
                        self.CM_BT_sum_of_squared_differences += BT_squared_diff
                    self.CM_reference_timeb = first_timeb
                elif self.aw.qmc.timeindex[0] == 0 or (self.CM_reference_timeb is not None and self.CM_reference_timeb != first_timeb):
                    # if CHARGE is not set reset readings, keep readings otherwise (eg. after DROP)
                    self.CM_reference_timeb = None
                    self.CM_ET_readings_count = 0
                    self.CM_ET_sum_of_squared_differences = 0
                    self.CM_BT_readings_count = 0
                    self.CM_BT_sum_of_squared_differences = 0
                # calc results
                if self.CM_ET_readings_count > 0:
                    t1 = numpy.sqrt(self.CM_ET_sum_of_squared_differences / self.CM_ET_readings_count)
                if self.CM_BT_readings_count > 0:
                    t2 = numpy.sqrt(self.CM_BT_sum_of_squared_differences / self.CM_BT_readings_count)
                return tx,t2,t1
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        return tx, -1, -1

    def connect_roastsee_NEXT(self) -> None:
        if self.aw.lebrew_roastseeNEXT is None:
            from artisanlib.lebrew import Lebrew_RoastSeeNEXT
            self.aw.lebrew_roastseeNEXT = Lebrew_RoastSeeNEXT(
                connected_handler=lambda : self.aw.sendmessageSignal.emit(QApplication.translate('Message', '{} connected').format('RoastSee NEXT'),True,None),
                disconnected_handler=lambda : self.aw.sendmessageSignal.emit(QApplication.translate('Message', '{} disconnected').format('RoastSee NEXT'),True,None))
            if not self.aw.lebrew_roastseeNEXT.client_started():
                self.aw.lebrew_roastseeNEXT.setLogging(self.aw.qmc.device_logging)
                self.aw.lebrew_roastseeNEXT.start()

    def RoastSeeNEXT_AGTRON_CRACK(self) -> tuple[float,float,float]:
        agtron:float = -1
        crack:float = -1
        self.connect_roastsee_NEXT()
        if self.aw.lebrew_roastseeNEXT is not None:
            agtron = self.aw.lebrew_roastseeNEXT.getAgtron()
            crack = self.aw.lebrew_roastseeNEXT.getCrack()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx, crack, agtron

    def RoastSeeNEXT_RoR_FoR(self) -> tuple[float,float,float]:
        cror:float = -1
        cfor:float = -1
        self.connect_roastsee_NEXT()
        if self.aw.lebrew_roastseeNEXT is not None:
            cror = self.aw.lebrew_roastseeNEXT.getRoR()
            cfor = self.aw.lebrew_roastseeNEXT.getFoR()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx, cfor, cror

    def RoastSeeNEXT_Distance_Time(self) -> tuple[float,float,float]:
        distance:float = -1
        time:float = -1
        self.connect_roastsee_NEXT()
        if self.aw.lebrew_roastseeNEXT is not None:
            distance = self.aw.lebrew_roastseeNEXT.getDistance()
            time = self.aw.lebrew_roastseeNEXT.getTime()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx, time, distance

    def RoastSeeNEXT_Yello(self) -> tuple[float,float,float]:
        yellow:float = -1
        self.connect_roastsee_NEXT()
        if self.aw.lebrew_roastseeNEXT is not None:
            yellow = self.aw.lebrew_roastseeNEXT.getYellow()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx, -1, yellow


    def virtual(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx,1.,1.

    def HH506RA(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH506RAtemperature()
        return tx,t2,t1

    def HH806AU(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH806AUtemperature()
        return tx,t2,t1

    def AmprobeTMD56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH806AUtemperature()
        return tx,t2,t1

    def MastechMS6514(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.MS6514temperature()
        return tx,t2,t1

    def DT301(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.DT301temperature()
        return tx,t2,t1

    def HH806W(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH806Wtemperature()
        return tx,t2,t1

    def DUMMY(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        return tx,0,0
#        x,y = self.aw.qmc.test()
#        return tx,x,y

    def Yocto_Meteo_HumTemp(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        hum:float|None = self.YoctoMeteoHUM()
        temp:float|None = self.YoctoMeteoTEMP()
        return tx,(-1 if temp is None else (fromCtoFstrict(temp) if self.aw.qmc.mode == 'F' else temp)),(1 if hum is None else hum)

    def Yocto_Meteo_Pressure(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        press:float|None = self.YoctoMeteoPRESS()
        pressure:float = -1
        temp:float = 23. # assume room temperature
        if press is not None:
            if self.aw.qmc.ambientTemp != 0:
                temp = (fromFtoCstrict(self.aw.qmc.ambientTemp) if self.aw.qmc.mode == 'F' else self.aw.qmc.ambientTemp)
            pressure = self.aw.qmc.barometricPressure(pressure, temp, self.aw.qmc.elevation)
        return tx,pressure,pressure

    def Phidget_TMP1000(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        temp:float|None = self.PhidgetHUM1000temperature()
        temperature:float = (-1 if temp is None else (fromCtoFstrict(temp) if self.aw.qmc.mode == 'F' else temp))
        return tx,temperature,temperature

    def Phidget_HUM1000_HumTemp(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        hum:float|None = self.PhidgetHUM1000humidity()
        temp:float|None = self.PhidgetHUM1000temperature()
        return tx,(-1 if temp is None else (fromCtoFstrict(temp) if self.aw.qmc.mode == 'F' else temp)),(1 if hum is None else hum)

    def Phidget_PRE1000(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        pre:float|None = self.PhidgetPRE1000pressure()
        pressure:float = -1.
        temp:float = 23. # assume room temperature
        if pre is not None:
            pressure = pre * 10. # convert to hPa/mbar
            if self.aw.qmc.ambientTemp != 0:
                temp = (fromFtoCstrict(self.aw.qmc.ambientTemp) if self.aw.qmc.mode == 'F' else self.aw.qmc.ambientTemp)
            pressure = self.aw.qmc.barometricPressure(pressure, temp, self.aw.qmc.elevation)
        return tx,temp,pressure

    def PHIDGET1045(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_1045)
        return tx,a,t

    def PHIDGET1048(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_1048,0)
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def PHIDGET1048_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_1048,1)
        return tx,t1,t2

    def PHIDGET1048_AT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_1048,2)
        return tx,t1,t2

    def PHIDGET1046(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1046temperature(0)
        return tx,t1,t2

    def PHIDGET1046_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1046temperature(1)
        return tx,t1,t2

    def PHIDGET_DAQ1500(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1046temperature(0,device_type=1)
        return tx,t1,t2

    def PHIDGET1051(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_1051)
        return tx,a,t

    def PHIDGET1011(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1011,0,'voltage')
        return tx,v1,v2

    def PHIDGET1018(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,0,'voltage')
        return tx,v1,v2

    def PHIDGET1018_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,1,'voltage')
        return tx,v1,v2

    def PHIDGET1018_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,2,'voltage')
        return tx,v1,v2

    def PHIDGET1018_78(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,3,'voltage')
        return tx,v1,v2

    def PHIDGET_DAQ1000_01(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1000,0,'voltage')
        return tx,v1,v2

    def PHIDGET_DAQ1000_23(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1000,1,'voltage')
        return tx,v1,v2

    def PHIDGET_DAQ1000_45(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1000,2,'voltage')
        return tx,v1,v2

    def PHIDGET_DAQ1000_67(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1000,3,'voltage')
        return tx,v1,v2

    def PHIDGET1011_D(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1011,0,'digital')
        return tx,v1,v2

    def PHIDGET1018_D(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,0,'digital')
        return tx,v1,v2

    def PHIDGET1018_D_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,1,'digital')
        return tx,v1,v2

    def PHIDGET1018_D_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,2,'digital')
        return tx,v1,v2

    def PHIDGET1018_D_78(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_1010_1013_1018_1019,3,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1200_01(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1200,0,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1200_23(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1200,1,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1300_01(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1300,0,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1300_23(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1300,1,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1301_01(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1301,0,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1301_23(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1301,1,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1301_45(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1301,2,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1301_67(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1301,3,'digital')
        return tx,v1,v2

    def PHIDGET_HUB0000_D(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,0,'digital')
        return tx,v1,v2

    def PHIDGET_HUB0000_D_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,1,'digital')
        return tx,v1,v2

    def PHIDGET_HUB0000_D_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,2,'digital')
        return tx,v1,v2

    def PHIDGET_HUB0000_D_0(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,0,API='digital',retry=False,single=True)
        return tx,v1,v2

    def PHIDGET_TMP1101(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_TMP1101,0)
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def PHIDGET_TMP1101_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_TMP1101,1)
        return tx,t1,t2

    def PHIDGET_TMP1101_AT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.PHIDGET1048temperature(DeviceID.PHIDID_TMP1101,2)
        return tx,t1,t2

    def PHIDGET_TMP1100(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_TMP1100)
        return tx,a,t

    def PHIDGET_TMP1200(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_TMP1200)
        return tx,a,t

    def PHIDGET_TMP1200_2(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_TMP1200,alternative_conf=True)
        return tx,a,t

    def PHIDGET_TMP1202(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_TMP1202)
        return tx,a,t

    def PHIDGET_TMP1202_2(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,a = self.PHIDGET1045temperature(DeviceID.PHIDID_TMP1202,
            alternative_conf=True)
        return tx,a,t

    def PHIDGET_HUB0000(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1  = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,0,'voltage')
        return tx,v1,v2

    def PHIDGET_HUB0000_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,1,'voltage')
        return tx,v1,v2

    def PHIDGET_HUB0000_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,2,'voltage')
        return tx,v1,v2

    def PHIDGET_HUB0000_0(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1  = self.PHIDGET1018values(DeviceID.PHIDID_HUB0000,0,API='voltage',retry=False,single=True)
        return tx,v1,v2

    def PHIDGET_DAQ1400_CURRENT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1400,0,'current')
        return tx,v1,v2

    def PHIDGET_DAQ1400_FREQUENCY(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1400,0,'frequency')
        return tx,v1,v2

    def PHIDGET_DAQ1400_DIGITAL(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1400,0,'digital')
        return tx,v1,v2

    def PHIDGET_DAQ1400_VOLTAGE(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_DAQ1400,0,'voltage')
        return tx,v1,v2

    def PHIDGET_VCP1000(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_VCP1000, 0, 'voltage', single=True)
        return tx,v1,v2

    def PHIDGET_VCP1001(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_VCP1001, 0, 'voltage', single=True)
        return tx,v1,v2

    def PHIDGET_VCP1002(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.PHIDGET1018values(DeviceID.PHIDID_VCP1002, 0, 'voltage', single=True)
        return tx,v1,v2

    def HOTTOP_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HOTTOPtemperatures()
        self.aw.qmc.hottop_TX = tx
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def HOTTOP_HF(self) -> tuple[float,float,float]:
        return self.aw.qmc.hottop_TX,self.aw.qmc.hottop_MAIN_FAN,self.aw.qmc.hottop_HEATER # time, Fan (chan2), Heater (chan1)

    def BEHMOR_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.BEHMORtemperatures(8,9)
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def BEHMOR_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.BEHMORtemperatures(10,11)
        return tx,t1,t2 # time, chan2, chan1

    def BEHMOR_56(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.BEHMORtemperatures(1,2)
        return tx,t1,t2 # time, chan2, chan1

    def BEHMOR_78(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.BEHMORtemperatures(3,4)
        return tx,t1,t2 # time, chan2, chan1

    def VICTOR86B(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t,_= self.HHM28multimeter()  #NOTE: val and symbols are type strings
        if 'L' in t:  #L = Out of Range
            return tx, -1, -1
        return tx,-1,float(t)

    # if force the optimizer is deactivated to ensure fetching fresh readings
    def S7(self,force:bool=False) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        self.aw.extraS7tx = tx
        t2,t1 = self.S7read(0,force)
        return self.aw.extraS7tx,t2,t1

    def S7_34(self) -> tuple[float,float,float]:
        t2,t1 = self.S7read(1)
        return self.aw.extraS7tx,t2,t1

    def S7_56(self) -> tuple[float,float,float]:
        t2,t1 = self.S7read(2)
        return self.aw.extraS7tx,t2,t1

    def S7_78(self) -> tuple[float,float,float]:
        t2,t1 = self.S7read(3)
        return self.aw.extraS7tx,t2,t1

    def S7_910(self) -> tuple[float,float,float]:
        t2,t1 = self.S7read(4)
        return self.aw.extraS7tx,t2,t1

    def S7_1112(self) -> tuple[float,float,float]:
        t2,t1 = self.S7read(5)
        return self.aw.extraS7tx,t2,t1

    def R1_DTBT(self) -> tuple[float,float,float]:
        if self.R1 is None:
            from artisanlib.aillio_r1 import AillioR1
            self.R1 = AillioR1()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        try:
            #removed batchcounter to address issue #667
            #if self.aw.qmc.batchcounter != -1:
            #    self.aw.qmc.batchcounter = self.R1.get_roast_number()
            self.aw.qmc.R1_BT = self.R1.get_bt()
            self.aw.qmc.R1_DT = self.R1.get_dt()
            self.aw.qmc.R1_DRUM = self.R1.get_drum() * 10
            self.aw.qmc.R1_VOLTAGE = self.R1.get_voltage()
            self.aw.qmc.R1_HEATER = self.R1.get_heater() * 10
            self.aw.qmc.R1_FAN = self.R1.get_fan() * 10
            self.aw.qmc.R1_BT_ROR = self.R1.get_bt_ror()
            self.aw.qmc.R1_EXIT_TEMP = self.R1.get_exit_temperature()
            self.aw.qmc.R1_STATE = self.R1.get_state()
            self.aw.qmc.R1_FAN_RPM = self.R1.get_fan_rpm()
            self.aw.qmc.R1_TX = tx
            newstate = self.R1.get_state_string()
            if newstate != self.aw.qmc.R1_STATE_STR:
                self.aw.qmc.R1_STATE_STR = newstate
                self.aw.sendmessage(QApplication.translate('Message', 'R1 state: ' + newstate))
            if self.aw.qmc.mode == 'F':
                self.aw.qmc.R1_DT = fromCtoFstrict(self.aw.qmc.R1_DT)
                self.aw.qmc.R1_BT = fromCtoFstrict(self.aw.qmc.R1_BT)
                self.aw.qmc.R1_EXIT_TEMP = fromCtoFstrict(self.aw.qmc.R1_EXIT_TEMP)
                self.aw.qmc.R1_BT_ROR = RoRfromCtoFstrict(self.aw.qmc.R1_BT_ROR)
        except Exception as exception: # pylint: disable=broad-except
            _log.exception(exception)
            error = QApplication.translate('Error Message', 'Aillio R1: ' + str(exception))
            self.aw.qmc.adderror(error)
        return tx, self.aw.qmc.R1_DT, self.aw.qmc.R1_BT

    def R1_BTIBTS(self) -> tuple[float,float,float]:
        self.R1_DTBT()
        tx = self.aw.qmc.timeclock.elapsedMilli()
        # DT is being used as IBTS.
        return tx, self.aw.qmc.R1_BT, self.aw.qmc.R1_DT

    def R2_BTIBTS(self) -> tuple[float,float,float]:
        if self.R1 is None:
            from artisanlib.aillio_r2 import AillioR2
            try:
                self.R1 = AillioR2()
            except Exception as exception: # pylint: disable=broad-except
                _log.exception(exception)
                error = QApplication.translate('Error Message', 'Aillio R2: ' + str(exception))
                self.aw.qmc.adderror(error)
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.R1 is not None:
            try:
                #removed batchcounter to address issue #667
                #if self.aw.qmc.batchcounter != -1:
                #    self.aw.qmc.batchcounter = self.R1.get_roast_number()
                self.aw.qmc.R1_BT = self.R1.get_bt()
                self.aw.qmc.R1_DT = self.R1.get_dt()
                self.aw.qmc.R1_DRUM = self.R1.get_drum() * 10
                self.aw.qmc.R1_VOLTAGE = self.R1.get_voltage()
                self.aw.qmc.R1_HEATER = self.R1.get_heater() * 10
                self.aw.qmc.R1_FAN = self.R1.get_fan() * 10
                self.aw.qmc.R1_BT_ROR = self.R1.get_bt_ror()
                self.aw.qmc.R1_DT_ROR = self.R1.get_dt_ror()
                self.aw.qmc.R1_EXIT_TEMP = self.R1.get_exit_temperature()
                self.aw.qmc.R1_STATE = self.R1.get_state()
                self.aw.qmc.R1_FAN_RPM = self.R1.get_fan_rpm()
                self.aw.qmc.R1_TX = tx
                newstate = self.R1.get_state_string()
                if newstate != self.aw.qmc.R1_STATE_STR:
                    self.aw.qmc.R1_STATE_STR = newstate
                    self.aw.sendmessage(QApplication.translate('Message', 'R2 state: ' + newstate))
                if self.aw.qmc.mode == 'F':
                    self.aw.qmc.R1_DT = fromCtoFstrict(self.aw.qmc.R1_DT)
                    self.aw.qmc.R1_BT = fromCtoFstrict(self.aw.qmc.R1_BT)
                    self.aw.qmc.R1_EXIT_TEMP = fromCtoFstrict(self.aw.qmc.R1_EXIT_TEMP)
                    self.aw.qmc.R1_BT_ROR = RoRfromCtoFstrict(self.aw.qmc.R1_BT_ROR)
                    self.aw.qmc.R1_DT_ROR = RoRfromCtoFstrict(self.aw.qmc.R1_DT_ROR)
            except Exception as exception: # pylint: disable=broad-except
                _log.exception(exception)
                error = QApplication.translate('Error Message', 'Aillio R2: ' + str(exception))
                self.aw.qmc.adderror(error)
        tx = self.aw.qmc.timeclock.elapsedMilli()
        # DT is being used as IBTS.
        return tx, self.aw.qmc.R1_BT, self.aw.qmc.R1_DT

    def R1_DRUM_BTROR(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.R1_TX
        return tx, self.aw.qmc.R1_DRUM, self.aw.qmc.R1_BT_ROR

    def R1_HF(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.R1_TX
        return tx, self.aw.qmc.R1_FAN, self.aw.qmc.R1_HEATER

    def R1_EXIT_TEMP_VOLT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.R1_TX
        return tx, self.aw.qmc.R1_EXIT_TEMP, self.aw.qmc.R1_VOLTAGE

    def R1_RPM_STATE(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.R1_TX
        return tx, self.aw.qmc.R1_FAN_RPM, self.aw.qmc.R1_STATE

    # if force the optimizer is deactivated to ensure fetching fresh readings
    def MODBUS(self,force:bool=False) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        self.aw.extraMODBUStx = tx
        t2,t1 = self.MODBUSread(force)
        return tx,t2,t1

    def MODBUS_34(self) -> tuple[float,float,float]:
        return self.aw.extraMODBUStx,self.aw.extraMODBUStemps[3],self.aw.extraMODBUStemps[2]

    def MODBUS_56(self) -> tuple[float,float,float]:
        return self.aw.extraMODBUStx,self.aw.extraMODBUStemps[5],self.aw.extraMODBUStemps[4]

    def MODBUS_78(self) -> tuple[float,float,float]:
        return self.aw.extraMODBUStx,self.aw.extraMODBUStemps[7],self.aw.extraMODBUStemps[6]

    def MODBUS_910(self) -> tuple[float,float,float]:
        return self.aw.extraMODBUStx,self.aw.extraMODBUStemps[9],self.aw.extraMODBUStemps[8]

    def MODBUS_1112(self) -> tuple[float,float,float]:
        return self.aw.extraMODBUStx,self.aw.extraMODBUStemps[11],self.aw.extraMODBUStemps[10]

    def HH802U(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH806AUtemperature()
        return tx,t2,t1

    def HH309(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    def HH309_34(self) -> tuple[float,float,float]:
        #return saved readings collected at self.CENTER309temperature()
        return self.aw.qmc.extra309TX,self.aw.qmc.extra309T4,self.aw.qmc.extra309T3

    def Digi_Sense_20250_07(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    def Extech42570(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    def CENTER309(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    #special function that collects extra T3 and T4 from center 309 while keeping compatibility
    def CENTER309_34(self) -> tuple[float,float,float]:
        #return saved readings collected at self.CENTER309temperature()
        return self.aw.qmc.extra309TX,self.aw.qmc.extra309T4,self.aw.qmc.extra309T3

    #special function that collects extra T3 and T4 from center 304 while keeping compatibility
    def CENTER304_34(self) -> tuple[float,float,float]:
        return self.CENTER309_34()

    def CENTER306(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER306temperature()
        return tx,t2,t1

    def CENTER305(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER306temperature()
        return tx,t2,t1

    def CENTER304(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    def CENTER303(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER303temperature()
        return tx,t2,t1

    def CENTER302(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER302temperature()
        return tx,t2,t1

    def CENTER301(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER303temperature()
        return tx,t2,t1

    def CENTER300(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER302temperature()
        return tx,t2,t1

    def TASI_TA612C(self) -> tuple[float,float,float]:
        self.aw.qmc.extraTASI_TA612C_TX = self.aw.qmc.timeclock.elapsedMilli()
        t1,t2 = self.TA612C_temperatures()
        return self.aw.qmc.extraTASI_TA612C_TX,t1,t2 # ET, BT

    def TASI_TA612C_34(self) -> tuple[float,float,float]:
        #return saved readings collected at self.TA612C()
        return self.aw.qmc.extraTASI_TA612C_TX,self.aw.qmc.extraTASI_TA612C_T4,self.aw.qmc.extraTASI_TA612C_T3

    def VOLTCRAFTK204(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER309temperature()
        return tx,t2,t1

    #especial function that collects extra T3 and T4 from Vol K204 while keeping compatibility
    def K204_34(self) -> tuple[float,float,float]:
        #return saved readings collected at self.CENTER309temperature()
        return self.aw.qmc.extra309TX,self.aw.qmc.extra309T4,self.aw.qmc.extra309T3

    def VOLTCRAFTK201(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER302temperature()
        return tx,t2,t1

    def VOLTCRAFTK202(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER306temperature()
        return tx,t2,t1

    def VOLTCRAFT300K(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER302temperature()
        return tx,t2,t1

    def VOLTCRAFT302KJ(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.CENTER303temperature()
        return tx,t2,t1

    def VOLTCRAFTPL125T2(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.VOLTCRAFTPL125T2temperature()
        return tx,t2,t1

    def VOLTCRAFTPL125T4(self) -> tuple[float,float,float]:
        t2,t1 = self.VOLTCRAFTPL125T4temperature()
        return self.aw.qmc.extraPL125T4TX,t2,t1

    #especial function that collects extra T3 and T4 from Vol PL125-T4 while keeping compatibility
    def VOLTCRAFTPL125T4_34(self) -> tuple[float,float,float]:
        #return saved readings collected at self.VOLTCRAFTPL125T4temperature()
        return self.aw.qmc.extraPL125T4TX,self.aw.qmc.extraPL125T4T4,self.aw.qmc.extraPL125T4T3

    def EXTECH421509(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.HH506RAtemperature()
        return tx,t2,t1

    def NONE(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.NONEtmp()
        return tx,t2,t1

    def ColorTrackSerial(self) -> tuple[float,float,float]:
        if self.colorTrackSerial is None:
            try:
                from artisanlib.colortrack import ColorTrack
                from artisanlib.atypes import SerialSettings
                colortrack_serial = SerialSettings(
                    port = self.comport,
                    baudrate = self.baudrate,
                    bytesize = self.bytesize,
                    stopbits = self.stopbits,
                    parity = self.parity,
                    timeout = self.timeout,
                    clear_HUPCL = False)
                self.colorTrackSerial = ColorTrack(serial=colortrack_serial)
                self.colorTrackSerial.setLogging(self.aw.qmc.device_logging)
                self.colorTrackSerial.start()
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
        tx = self.aw.qmc.timeclock.elapsedMilli()
        color = (-1 if self.colorTrackSerial is None else self.colorTrackSerial.getColor())
        return tx,color,color

    def ColorTrackBT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.colorTrackBT is None:
            try:
                from artisanlib.colortrack import ColorTrackBLE
                self.colorTrackBT = ColorTrackBLE(
                    self.aw.colorTrack_mean_window_size,
                    self.aw.colorTrack_median_window_size,
                    connected_handler=lambda : self.aw.sendmessageSignal.emit(QApplication.translate('Message', '{} connected').format('ColorTrack'),True,None),
                    disconnected_handler=lambda : self.aw.sendmessageSignal.emit(QApplication.translate('Message', '{} disconnected').format('ColorTrack'),True,None))
                self.colorTrackBT.start()
            except Exception as e: # pylint: disable=broad-except
                _log.error(e)
            return tx, -1, -1
        color_mean, color_median = self.colorTrackBT.getColor()
        return tx, color_median, color_mean # ch1: mean, ch2: median

    def ARDUINOTC4(self) -> tuple[float,float,float]:
        self.aw.qmc.extraArduinoTX = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.ARDUINOTC4temperature()
        return self.aw.qmc.extraArduinoTX,t2,t1

    def ARDUINOTC4_34(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.extraArduinoTX
        t1 = self.aw.qmc.extraArduinoT1
        t2 = self.aw.qmc.extraArduinoT2
        return tx,t2,t1

    def ARDUINOTC4_56(self) -> tuple[float,float,float]: # heater / fan DUTY %
        tx = self.aw.qmc.extraArduinoTX
        t1 = self.aw.qmc.extraArduinoT3
        t2 = self.aw.qmc.extraArduinoT4
        return tx,t2,t1

    def ARDUINOTC4_78(self) -> tuple[float,float,float]: # PID SV / internal temp
        tx = self.aw.qmc.extraArduinoTX
        t1 = self.aw.qmc.extraArduinoT5
        t2 = self.aw.qmc.extraArduinoT6
        return tx,t2,t1

    def ARC_BTET(self) -> tuple[float,float,float]:
        self.aw.qmc.extraArduinoTX = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.ARDUINOTC4temperature('3400') # t1 = chan4 (ET/Drum); t2 = chan3 (BT)
# if the machine would return 4 channel (see comment in ARC_BTET above, one could fetch data with two requests (still a CHAN is needed before every READ!)
#        t2,t1 = self.ARDUINOTC4temperature("3412") # t1 = chan4 (ET/Drum); t2 = chan3 (BT); t3 = chan1 (MET/Exhaust); t4 = chan2 (IT)
        return self.aw.qmc.extraArduinoTX,t1,t2 # tx, ET, BT

    def ARC_METIT(self) -> tuple[float,float,float]:
        self.aw.qmc.extraArduinoTX = self.aw.qmc.timeclock.elapsedMilli()
        self.SP = self.aw.ser.SP # we link to the serial port object of the main device
        if not self.SP.is_open:
            # for proper serial error message set the serial parameters from main serial port object
            self.comport = self.SP.port or self.comport
            self.baudrate = self.SP.baudrate
            self.bytesize = self.SP.bytesize
            self.parity = self.SP.parity
            self.stopbits = round(self.SP.stopbits)
            self.timeout = self.SP.timeout or self.timeout
        t1,t2 = self.ARDUINOTC4temperature('1200') # t1 = chan1 (MET/Exhaust); t2 = chan2 (IT)
# if the machine would return 4 channel (see comment in ARC_BTET above, one could fetch data with two requests (still a CHAN is needed before every READ!)
#        t1 = self.aw.qmc.extraArduinoT1
#        t2 = self.aw.qmc.extraArduinoT2
        return self.aw.qmc.extraArduinoTX,t2,t1 # tx, Extra2 (IT), Extra1 (MET)

    def HB_BTET(self) -> tuple[float,float,float]:
        self.aw.qmc.extraArduinoTX = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.ARDUINOTC4temperature('1300') # t2 = chan1 (Inlet); t1 = chan3 (BT)
        return self.aw.qmc.extraArduinoTX,t2,t1 # tx, ET, BT

    def HB_DTIT(self) -> tuple[float,float,float]:
        self.aw.qmc.extraArduinoTX = self.aw.qmc.timeclock.elapsedMilli()
        self.SP = self.aw.ser.SP # we link to the serial port object of the main device
        if not self.SP.is_open:
            # for proper serial error message set the serial parameters from main serial port object
            self.comport = self.SP.port or self.comport
            self.baudrate = self.SP.baudrate
            self.bytesize = self.SP.bytesize
            self.parity = self.SP.parity
            self.stopbits = round(self.SP.stopbits)
            self.timeout = self.SP.timeout or self.timeout
        t2,t1 = self.ARDUINOTC4temperature('2400')  # t2 = Extra2 = chan2 (Exhaust/MET); t1 = Extra1 = chan4 (ET/Drum)
        return self.aw.qmc.extraArduinoTX,t2,t1 # tx, Extra2, Extra1

    def HB_AT(self) -> tuple[float,float,float]:
        t = self.aw.qmc.extraArduinoT6
        return self.aw.qmc.extraArduinoTX,t,t

    def WSextractData(self, channel:int, data:dict[str, Any]) -> float:
        if self.aw.ws.channel_nodes[channel] != '' and self.aw.ws.channel_nodes[channel] in data:
            # channel active and data available
            res:float = float(data[self.aw.ws.channel_nodes[channel]])
            # convert temperature scale
            m = self.aw.ws.channel_modes[channel]
            if m == 1 and self.aw.qmc.mode == 'F':
                return fromCtoFstrict(res)
            if m == 2 and self.aw.qmc.mode == 'C':
                return fromFtoCstrict(res)
            return res
        return -1

    #returns v1,v2 from a connected WebService device
    # mode=0 to read ch1+2
    # mode=1 to read ch3+4
    # mode=2 to read ch5+6
    # mode=3 to read ch7+8
    # mode=4 to read ch9+10
    def WSread(self,mode:int) -> tuple[float,float,float]:
        # update data
        if mode == 0 and self.aw.ws.request_data_command != '':
            # if device is the main WebSocket device and the request data command is set we request a full set of data using the request data command
            try:
                self.aw.ws.tx = self.aw.qmc.timeclock.elapsedMilli()
                res:dict[str,Any]|None = self.aw.ws.send({self.aw.ws.command_node: self.aw.ws.request_data_command})
                if res is not None and self.aw.ws.data_node in res:
                    data:dict[str,Any] = res[self.aw.ws.data_node]
                    for c in range(self.aw.ws.channels):
                        self.aw.ws.readings[c] = self.WSextractData(c, data)

            except Exception: # pylint: disable=broad-except
                self.aw.ws.readings = [-1.0]*self.aw.ws.channels
        else:
            self.aw.ws.tx = self.aw.qmc.timeclock.elapsedMilli()
            for i in [0,1]:
                c = mode*2+i
                if self.aw.ws.channel_requests[c] != '':
                    self.aw.ws.readings[c] = -1
                    try:
                        res = self.aw.ws.send({self.aw.ws.command_node: self.aw.ws.channel_requests[c]})
                        if res is not None and self.aw.ws.data_node in res:
                            data = res[self.aw.ws.data_node]
                            self.aw.ws.readings[c] = self.WSextractData(c,data)
                        else:
                            self.aw.ws.readings[c] = -1
                    except Exception: # pylint: disable=broad-except
                        pass

        # return requested data
        return self.aw.ws.tx,self.aw.ws.readings[mode*2+1],self.aw.ws.readings[mode*2]

    def WS(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.WSread(0)
        return tx,t2,t1

    def WS_34(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.WSread(1)
        return tx,t2,t1

    def WS_56(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.WSread(2)
        return tx,t2,t1

    def WS_78(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.WSread(3)
        return tx,t2,t1

    def WS_910(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.WSread(4)
        return tx,t2,t1

#

    #returns v1,v2 from a connected WebService device
    # mode=0 to read ch1+2
    # mode=1 to read ch3+4
    # mode=2 to read ch5+6
    # mode=3 to read ch7+8
    # mode=4 to read ch9+10
    # mode=5 to read ch11+12
    def MQTTread(self, mode:int) -> tuple[float,float,float]:
        return self.aw.qmc.timeclock.elapsedMilli(), self.aw.mqtt.readings[mode*2+1], self.aw.mqtt.readings[mode*2]

    def MQTT_12(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(0)
        return tx,t2,t1

    def MQTT_34(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(1)
        return tx,t2,t1

    def MQTT_56(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(2)
        return tx,t2,t1

    def MQTT_78(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(3)
        return tx,t2,t1

    def MQTT_910(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(4)
        return tx,t2,t1

    def MQTT_1112(self) -> tuple[float,float,float]:
        tx,t2,t1 = self.MQTTread(4)
        return tx,t2,t1

#

    def YOCTO_thermo(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(0)
        return tx,v1,v2

    def Yocto_4_20mA_Rx(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(4,'Yocto-4-20mA-Rx')
        return tx,v1,v2

    def Yocto_0_10V_Rx(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(4,'Yocto-0-10V-Rx')
        return tx,v1,v2

    def Yocto_milliVolt_Rx(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(4,'Yocto-milliVolt-Rx')
        return tx,v1,v2

    def Yocto_Serial(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(4,'Yocto-Serial')
        return tx,v1,v2

    def Yocto_Power(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(5)
        return tx,v1,v2

    def Yocto_Energy(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(6)
        return tx,v1,v2

    def Yocto_Voltage(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(7)
        return tx,v1,v2

    def Yocto_Current(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(8)
        return tx,v1,v2

    def Yocto_Sensor(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(9)
        return tx,v1,v2

    def YOCTO_pt100(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(1)
        return tx,v1,v2

    def YOCTO_IR(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        v2,v1 = self.YOCTOtemperatures(2)
        return tx,v2,v1

    def SantokerR_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santokerR is not None:
            t1 = self.aw.santokerR.getET()
            t2 = self.aw.santokerR.getBT()
            if self.aw.qmc.mode == 'F':
                t1 = fromCtoFstrict(t1)
                t2 = fromCtoFstrict(t2)
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def Santoker_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = self.aw.santoker.getET()
            t2 = self.aw.santoker.getBT()
            if self.aw.qmc.mode == 'F':
                t1 = fromCtoFstrict(t1)
                t2 = fromCtoFstrict(t2)
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def Santoker_PF(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = self.aw.santoker.getAir()
            t2 = self.aw.santoker.getPower()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, Air (chan2), Power (chan1)

    def Santoker_D(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = -1
            t2 = self.aw.santoker.getDrum()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, -- (chan2), Drum (chan1)

    def Santoker_IB(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = self.aw.santoker.getBoard()
            t2 = self.aw.santoker.getIR()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, Board (chan2), IR (chan1)

    def Santoker_XY(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = self.aw.santoker.getETlegacy()
            t2 = self.aw.santoker.getBTlegacy()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET Legacy (chan2), BT Legacy (chan1)

    def Santoker_RR(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.santoker is not None:
            t1 = self.aw.santoker.getET_RoR()
            t2 = self.aw.santoker.getBT_RoR()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET RoR (chan2), BT RoR (chan1)

    def BlueDOT_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.thermoworksBlueDOT is not None:
            t1 = self.aw.thermoworksBlueDOT.getET()
            t2 = self.aw.thermoworksBlueDOT.getBT()
            if self.aw.qmc.mode == 'F':
                t1 = fromCtoFstrict(t1)
                t2 = fromCtoFstrict(t2)
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def Mugma_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.mugma is not None:
            t1 = self.aw.mugma.getET()
            t2 = self.aw.mugma.getBT()
            if self.aw.qmc.mode == 'F':
                t1 = fromCtoFstrict(t1)
                t2 = fromCtoFstrict(t2)
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def Mugma_HeaterFan(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.mugma is not None:
            t1 = self.aw.mugma.getFan()
            t2 = self.aw.mugma.getHeater()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, Fan (chan2), Heater (chan1)

    def Mugma_HeaterCatalyzer(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.mugma is not None:
            t1 = self.aw.mugma.getCatalyzer()
            t2 = self.aw.mugma.getHeater()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, Catalyzer (chan2), Heater (chan1)

    def Mugma_SV(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.mugma is not None:
            t1 = t2 = self.aw.mugma.getSV()
        else:
            t1 = t2 = -1
        return tx,t1,t2 # time, SV (chan2), SV (chan1)

    def Kaleido_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
#        _sid:int = 0
        if self.aw.kaleido is not None:
            t1, t2, _sid = self.aw.kaleido.getBTET()
# it remains unclear what those machine exactly report and when. In some cases processingn this event flag can lead to unfavorable situations so we do not process them at all
# now the syncing of those event flags can be user configurable and is by default OFF
            if self.aw.qmc.flagstart:
                try:
                    event_flag:int = _sid & 15 # last 4 bits of the sid
                    if len(self.aw.kaleidoEventFlags)>0 and self.aw.kaleidoEventFlags[0] and event_flag == 1 and self.aw.qmc.timeindex[0] == -1:
                        self.aw.qmc.markChargeSignal.emit(True) # CHARGE
    #                elif event_flag == 2 and self.aw.qmc.TPalarmtimeindex is None:
    #                    self.aw.qmc.markTPSignal.emit() # TP
                    elif len(self.aw.kaleidoEventFlags)>1 and self.aw.kaleidoEventFlags[1] and event_flag == 3 and self.aw.qmc.timeindex[1] == 0:
                        self.aw.qmc.markDRYSignal.emit(True) # DRY
                    elif len(self.aw.kaleidoEventFlags)>2 and self.aw.kaleidoEventFlags[2] and event_flag == 4 and self.aw.qmc.timeindex[2] == 0:
                        self.aw.qmc.markFCsSignal.emit(True) # FCs
                    elif len(self.aw.kaleidoEventFlags)>3 and self.aw.kaleidoEventFlags[3] and event_flag == 5 and self.aw.qmc.timeindex[3] == 0:
                        self.aw.qmc.markFCeSignal.emit(True) # FCe
                    elif len(self.aw.kaleidoEventFlags)>4 and self.aw.kaleidoEventFlags[4] and event_flag == 6 and self.aw.qmc.timeindex[4] == 0:
                        self.aw.qmc.markSCsSignal.emit(True) # SCs
                    elif len(self.aw.kaleidoEventFlags)>5 and self.aw.kaleidoEventFlags[5] and event_flag == 7 and self.aw.qmc.timeindex[5] == 0:
                        self.aw.qmc.markSCeSignal.emit(True) # SCe
                    elif len(self.aw.kaleidoEventFlags)>6 and self.aw.kaleidoEventFlags[6] and (event_flag == 8 and self.aw.qmc.timeindex[6] == 0 and
                        self.aw.qmc.timeindex[0] > -1 and self.aw.qmc.autoDropIdx == 0 and
                        (self.aw.qmc.timex[-1] - self.aw.qmc.timex[self.aw.qmc.timeindex[0]]) > 7*60):
                        # only after 7min into the roast and if CHARGE is marked
                        self.aw.qmc.autoDropIdx = len(self.aw.qmc.timex) - 2
                        self.aw.qmc.markDropSignal.emit(True) # DROP
    #                elif event_flag == 9 and self.aw.qmc.timeindex[0] > -1 and self.aw.qmc.timeindex[6] >= 0 and self.aw.qmc.timeindex[7] == 0:
    #                    self.aw.qmc.markCoolSignal.emit(True) # COOL
                except Exception as e: # pylint: disable=broad-except
                    _log.error(e)
        return tx,t2,t1 # time, ET (chan2), BT (chan1)



    def Kaleido_SVAT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.kaleido is not None:
            t1,t2 = self.aw.kaleido.getSVAT()
            # if in Kaleido PID mode, we turn adjust the SV if TS data changes to sync with the machine state
            if self.aw.kaleidoPID:
                try:
                    ts = round(t1)
                    self.aw.setSVSignal.emit(ts)
                except Exception as e: # pylint: disable=broad-except
                    _log.error(e)
        else:
            t1 = t2 = -1
        return tx,t2,t1 # time, AT (chan2), SV (chan1)

    def Kaleido_DrumAH(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.kaleido is not None:
            t1,t2 = self.aw.kaleido.getDrumAH()
            # if in Kaleido PID mode, we turn ArtisanPID ON/OFF if AH signal changes to sync with the machine state
            if self.aw.kaleidoPID:
                try:
                    ah = bool(round(t2))
                    if ah and not self.aw.pidcontrol.pidActive:
                        # machine says its PID is on, we reflect this on the Artisan side
                        self.aw.pidOnSignal.emit()
                    elif not ah and self.aw.pidcontrol.pidActive:
                        # machine says its PID is off, we reflect this on the Artisan side
                        self.aw.pidOffSignal.emit()
                except Exception as e: # pylint: disable=broad-except
                    _log.error(e)
        else:
            t1 = t2 = -1
        return tx,t2,t1 # time), AH (chan2), Drum (chan1)

    def Kaleido_HeaterFan(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        if self.aw.kaleido is not None:
            t1,t2 = self.aw.kaleido.getHeaterFan()
        else:
            t1 = t2 = -1
        return tx,t2,t1 # time, Fan (chan2), Heater (chan1)

# Orbiter

    def Orbiter_BTET(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.orbiter is not None:
            t1 = self.aw.orbiter.getBT(self.aw, self.aw.qmc.current_time())
            t2 = self.aw.orbiter.getET()

            # autoCHARGE/autoDROP triggered by machine
            if self.aw.qmc.flagstart:
                if self.aw.qmc.timeindex[0] == -1 and self.aw.orbiter.isRoaster_Roasting:
                    self.aw.qmc.markChargeSignal.emit(True) # CHARGE
                elif (self.aw.qmc.timeindex[0] > -1 and self.aw.qmc.timeindex[6] == 0 and
                        self.aw.orbiter.isRoaster_Cooling):
                    #self.aw.qmc.autoDropIdx = len(self.aw.qmc.timex) - 1
                    self.aw.qmc.markDropSignal.emit(True) # DROP

        return tx,t2,t1

    def Orbiter_ITDT(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.orbiter is not None:
            t1 = self.aw.orbiter.getIT()
            t2 = self.aw.orbiter.getDT()
        return tx,t2,t1 # time, DT (chan2), IT (chan1)

    def Orbiter_Sound_Drum(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.orbiter is not None:
            t1 = self.aw.orbiter.getSound()
            t2 = self.aw.orbiter.getDrum()
        return tx,t2,t1 # time, Drum (chan2), Sound (chan1)

    def Orbiter_Damper_Heater(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.orbiter is not None:
            t1 = self.aw.orbiter.getDamper()
            t2 = self.aw.orbiter.getHeater()
        return tx,t2,t1 # time, Heater (chan2), Damper (chan1)

    def Orbiter_Air_RoR(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.orbiter is not None:
            t1 = self.aw.orbiter.getAir()
            t2 = self.aw.orbiter.getRoR()
        return tx,t2,t1 # time, RoR (chan2), Air (chan1)

# IKAWA

    def Ikawa(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.ikawa is not None:
            self.aw.ikawa.TX = tx
            self.aw.ikawa.getData()
            t1 = self.aw.ikawa.ET
            t2 = self.aw.ikawa.BT
            if self.aw.qmc.mode == 'F':
                t1 = fromCtoFstrict(t1)
                t2 = fromCtoFstrict(t2)
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def Ikawa_SetRpm(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.ikawa is not None:
            if self.aw.ikawa.TX:
                tx = self.aw.ikawa.TX
            t1 = self.aw.ikawa.RPM
            t2 = self.aw.ikawa.SP
            if self.aw.qmc.mode == 'F':
                t2 = fromCtoFstrict(t2)
        return tx,t1,t2 # time, RPM (chan2), SET (chan1)

    def Ikawa_HeaterFan(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.ikawa is not None:
            if self.aw.ikawa.TX:
                tx = self.aw.ikawa.TX
            t1 = self.aw.ikawa.fan
            t2 = self.aw.ikawa.heater
        return tx,t1,t2 # time, Fan (chan2), Heater (chan1)

    def Ikawa_State(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.ikawa is not None:
            if self.aw.ikawa.TX:
                tx = self.aw.ikawa.TX
            t1 = self.aw.ikawa.absolute_humidity
            t2 = self.aw.ikawa.state
        return tx,t1,t2 # time, Absolute Humidity [g/m^3] (chan2), State (chan1)

    def Ikawa_MROR(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.ikawa is not None:
            if self.aw.ikawa.TX:
                tx = self.aw.ikawa.TX
            t1 = self.aw.ikawa.humidity_roc_dir
            t2 = self.aw.ikawa.humidity_roc
        return tx,t1,t2 # time, Humidity/Moisture RoR Direction (chan2), Humidity/Moisture RoR (chan1)

    def SR900(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.sr900 is not None:
            self.aw.sr900.TX = tx
            t1 = self.aw.sr900.ET
            t2 = self.aw.sr900.BT
            if self.aw.qmc.mode == 'C':
                # the roaster reports natively in Fahrenheit
                if t1 != -1:
                    t1 = fromFtoCstrict(t1)
                if t2 != -1:
                    t2 = fromFtoCstrict(t2)

            # autoCHARGE/autoDROP triggered by machine.
            # A fluid bed is charged into a cold chamber and its BT rises monotonically from ambient,
            # so there is no BT break for the generic autoCHARGE detection to find and CHARGE has to
            # come from the roaster. Both states are reported whether they were entered by our own
            # command or at the roaster itself, and also when Artisan connects to a roast already
            # under way, for which the roaster sends no STARTED at all
            if self.aw.qmc.flagstart:
                if self.aw.qmc.timeindex[0] == -1 and self.aw.sr900.isRoasting:
                    self.aw.qmc.markChargeSignal.emit(True) # CHARGE
                elif (self.aw.qmc.timeindex[0] > -1 and self.aw.qmc.timeindex[6] == 0 and
                        self.aw.sr900.isCooling):
                    self.aw.qmc.markDropSignal.emit(True) # DROP
        return tx,t1,t2 # time, ET (chan2), BT (chan1)

    def SR900_HeaterFan(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.sr900 is not None:
            if self.aw.sr900.TX:
                tx = self.aw.sr900.TX
            t1 = self.aw.sr900.fan
            t2 = self.aw.sr900.heater
        return tx,t1,t2 # time, Fan (chan2), Heater (chan1)

    def SR900_State(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t1:float = -1
        t2:float = -1
        if self.aw.sr900 is not None:
            if self.aw.sr900.TX:
                tx = self.aw.sr900.TX
            t1 = self.aw.sr900.roast_time
            t2 = self.aw.sr900.state
        return tx,t1,t2 # time, roast time (chan2), State (chan1)

    def TEVA18B(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.TEVA18Btemperature()
        return tx,t2,t1

    def EXTECH755(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        t2,t1 = self.EXTECH755pressure()
        return tx,t2,t1

    # EXTECH755 Device
    # returns t1,t2 from EXTECH 755. By Bailey Glen
    def EXTECH755pressure(self, retry:int=2) -> tuple[float,float]:
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(b'\x56\xaa\x01')
                r = self.SP.read(10)
                if len(r) == 10:
                    ##Single  line to return pressure twice. obviously only need to do this once.
                    # Takes the last 5 of the 10 byte signal, which is ascii for a float
                    try:
                        self.EXTECH755PrevTemp = float(r[5:])
                        return self.EXTECH755PrevTemp, self.EXTECH755PrevTemp
                    except Exception: # pylint: disable=broad-except
                        if retry:
                            return self.EXTECH755pressure(retry=retry - 1)
                        nbytes = len(r)
                        self.aw.qmc.adderror(QApplication.translate('Error Message',
                                                               'Extech755pressure(): conversion error, {0} bytes received'
                                                               ).format(nbytes))
                        if self.EXTECH755PrevTemp != -1:
                            s = self.EXTECH755PrevTemp
                            self.EXTECH755PrevTemp = -1
                            return s,s
                    return -1,-1
                if retry:
                    return self.EXTECH755pressure(retry=retry - 1)
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message',
                                                               'Extech755pressure(): {0} bytes received but 10 needed'
                                                               ).format(nbytes))
                if self.EXTECH755PrevTemp != -1:
                    s = self.EXTECH755PrevTemp
                    self.EXTECH755PrevTemp = -1
                    return s,s
                return -1,-1
            return -1, -1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message', 'Exception:'
                                                    ) + ' ser.EXTECH755pressure() {0}').format(str(ex)),
                            getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1, -1
        finally:
            # note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize) + ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial(
                    'EXTECH755: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(b'\x56\xaa\x01')) + ' || Rx = ' + cmd2str(
                        binascii.hexlify(r[5:])))

    #multimeter
    def HHM28(self) -> tuple[float,float,float]:
        tx = self.aw.qmc.timeclock.elapsedMilli()
        val,symbols= self.HHM28multimeter()  #NOTE: val and symbols are type strings
        #temporary fix to display the output
        self.aw.sendmessage(val + symbols)
        if 'L' in val:  #L = Out of Range
            return tx, 0., 0.
##        else:
##            #read quantifier symbols
##            if "n" in symbols:
##                val /= 1000000000.
##            elif "u" in symbols:
##                val /= 1000000.
##            elif "m" in symbols:
##                val /= 1000.
##            elif "k" in symbols:
##                val *= 1000.
##            elif "M" in symbols:
##                val *= 1000000.
            ### not finished
        return tx, 0., float(val)   #send a 0. as second reading because the meter only returns one reading


#--------------------------------------



    # connects to a Yocto Meteo, returns current humidity value
    def YoctoMeteoHUM(self) -> float|None:
        try:
            self.YOCTOimportLIB() # first import the lib
            from yoctopuce.yocto_humidity import YHumidity # type: ignore[import-untyped]
            HUMsensor = YHumidity.FirstHumidity()
            if HUMsensor is not None and HUMsensor.isOnline():
                return float(cast(float, HUMsensor.get_currentValue()))
            return None
        except Exception: # pylint: disable=broad-except
            return None

    # connects to a Yocto Meteo, returns current temperature value
    def YoctoMeteoTEMP(self) -> float|None:
        try:
            self.YOCTOimportLIB() # first via import the lib
            from yoctopuce.yocto_temperature import YTemperature
            METEOsensor = self.getNextYOCTOsensorOfType(3,[],YTemperature.FirstTemperature()) # pyright:ignore[reportUnknownArgumentType]
            if METEOsensor is not None and METEOsensor.isOnline():
                serial = METEOsensor.get_module().get_serialNumber()
                tempCh = YTemperature.FindTemperature(serial + '.temperature')
                if tempCh.isOnline():
                    return float(cast(float, tempCh.get_currentValue()))
                return None
            return None
        except Exception: # pylint: disable=broad-except
            return None

    # connects to a Yocto Meteo, returns current pressure value
    def YoctoMeteoPRESS(self) -> float|None:
        try:
            self.YOCTOimportLIB() # first via import the lib
            from yoctopuce.yocto_pressure import YPressure # type: ignore[import-untyped]
            PRESSsensor = YPressure.FirstPressure()
            if PRESSsensor is not None and PRESSsensor.isOnline():
                return float(cast(float, PRESSsensor.get_currentValue()))
            return None
        except Exception: # pylint: disable=broad-except
            return None

    # connects to a Phidgets TMP1000, returns current temperature value and stays connected
    # NOTE: disconnected devices still physically attached can introduce signals that are not filtered by the HUB and thus
    # can disturb and even crash the HUB. Thus we keep the device channel attached as long as possible
    def PhidgetTMP1000temperature(self) -> float|None:
        _log.debug('PhidgetTMP1000temperature')
        try:
            # Temperature
            if self.aw.ser.TMP1000temp is None:
                self.aw.ser.TMP1000temp = PhidgetTemperatureSensor()
            if not self.aw.ser.TMP1000temp.getAttached() and self.aw.qmc.phidgetManager is not None:
                ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                    'PhidgetTemperatureSensor',
                    DeviceID.PHIDID_TMP1000,
                    remote=self.aw.qmc.phidgetRemoteFlag,
                    remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser:
                    self.aw.ser.TMP1000temp.setDeviceSerialNumber(ser)
                    if port is not None:
                        self.aw.ser.TMP1000temp.setHubPort(port)  # explicitly set the port to where the HUM is attached
                    if self.aw.qmc.phidgetRemoteFlag:
                        self.addPhidgetServer()
                    if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                        self.aw.ser.TMP1000temp.setIsRemote(True)
                        self.aw.ser.TMP1000temp.setIsLocal(False)
                    self.aw.ser.TMP1000temp.openWaitForAttachment(1500)
                    if self.aw.ser.TMP1000temp.getAttached():
                        _log.debug('Phidget TMP1000 temperature channel attached')
                        libtime.sleep(0.3)
                        # note that we do not register the attach in the aw.qmc.phidgetManager as we only support one of those devices
                    else:
                        _log.debug('Phidget TEMP1000 temperature could not be attached')
            if self.aw.ser.TMP1000temp.getAttached():
                res = float(self.aw.ser.TMP1000temp.getTemperature())
                _log.debug('Phidget TMP1000 temperature received: %s', res)
                return res
            return None
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            if self.aw.ser.TMP1000temp is not None:
                try:
                    self.aw.ser.TMP1000temp.close()
                except Exception: # pylint: disable=broad-except
                    pass
                self.aw.ser.TMP1000temp = None
            return None

    # connects to a Phidgets HUM1000 temp channel, returns current temperature value in C and stays connected
    # NOTE: disconnected devices still physically attached can introduce signals that are not filtered by the HUB and thus
    # can disturb and even crash the HUB. Thus we keep the device channel attached as long as possible
    def PhidgetHUM1000temperature(self) -> float|None:
        _log.debug('PhidgetHUM1000temperature')
        try:
            # HUM Temperature
            if self.aw.ser.PhidgetHUMtemp is None:
                self.aw.ser.PhidgetHUMtemp = PhidgetTemperatureSensor()
            if not self.aw.ser.PhidgetHUMtemp.getAttached() and self.aw.qmc.phidgetManager is not None:
                ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                    'PhidgetTemperatureSensor',
                    DeviceID.PHIDID_HUM1000,
                    remote=self.aw.qmc.phidgetRemoteFlag,
                    remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is None:
                    ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                        'PhidgetTemperatureSensor',
                        DeviceID.PHIDID_HUM1001,
                        remote=self.aw.qmc.phidgetRemoteFlag,
                        remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser:
                    self.aw.ser.PhidgetHUMtemp.setDeviceSerialNumber(ser)
                    if port is not None:
                        self.aw.ser.PhidgetHUMtemp.setHubPort(port)  # explicitly set the port to where the HUM is attached
                    if self.aw.qmc.phidgetRemoteFlag:
                        self.addPhidgetServer()
                    if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                        self.aw.ser.PhidgetHUMtemp.setIsRemote(True)
                        self.aw.ser.PhidgetHUMtemp.setIsLocal(False)
                    self.aw.ser.PhidgetHUMtemp.openWaitForAttachment(1500)
                    if self.aw.ser.PhidgetHUMtemp.getAttached():
                        _log.debug('Phidget HUM100x temperature channel attached')
                        libtime.sleep(0.3)
                        # note that we do not register the attach in the aw.qmc.phidgetManager as we only support one of those devices
                    else:
                        _log.debug('Phidget HUM100x temperature could not be attached')
            if self.aw.ser.PhidgetHUMtemp.getAttached():
                res = float(self.aw.ser.PhidgetHUMtemp.getTemperature())
                _log.debug('Phidget HUM100x temperature received: %s', res)
                # we don't close the HUM here, but in closePhidgetAMBIENTs
                return res
            return None
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            if self.aw.ser.PhidgetHUMhum is not None:
                try:
                    self.aw.ser.PhidgetHUMhum.close()
                except Exception: # pylint: disable=broad-except
                    pass
                self.aw.ser.PhidgetHUMhum = None
            return None

    # connects to a Phidgets HUM1000 hum channel, returns current humidity value and stays connected
    # NOTE: disconnected devices still physically attached can introduce signals that are not filtered by the HUB and thus
    # can disturb and even crash the HUB. Thus we keep the device channel attached as long as possible
    def PhidgetHUM1000humidity(self) -> float|None:
        _log.debug('PhidgetHUM1000humidity')
        try:
            # HUM Humidity
            if self.aw.ser.PhidgetHUMhum is None:
                self.aw.ser.PhidgetHUMhum = PhidgetHumiditySensor()
            if not self.aw.ser.PhidgetHUMhum.getAttached() and self.aw.qmc.phidgetManager is not None:
                ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                    'PhidgetTemperatureSensor',
                    DeviceID.PHIDID_HUM1000,
                    remote=self.aw.qmc.phidgetRemoteFlag,
                    remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is None:
                    ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                        'PhidgetTemperatureSensor',
                        DeviceID.PHIDID_HUM1001,
                        remote=self.aw.qmc.phidgetRemoteFlag,
                        remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser:
                    self.aw.ser.PhidgetHUMhum.setDeviceSerialNumber(ser)
                    if port is not None:
                        self.aw.ser.PhidgetHUMhum.setHubPort(port)  # explicitly set the port to where the HUM is attached
                    if self.aw.qmc.phidgetRemoteFlag:
                        self.addPhidgetServer()
                    if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                        self.aw.ser.PhidgetHUMhum.setIsRemote(True)
                        self.aw.ser.PhidgetHUMhum.setIsLocal(False)
                    self.aw.ser.PhidgetHUMhum.openWaitForAttachment(1500)
                    if self.aw.ser.PhidgetHUMhum.getAttached():
                        _log.debug('Phidget HUM100x humidity channel attached')
                        libtime.sleep(0.3)
                        # note that we do not register the attach in the aw.qmc.phidgetManager as we only support one of those devices
                    else:
                        _log.debug('Phidget HUM100x humidity could not be attached')
            if self.aw.ser.PhidgetHUMhum.getAttached():
                res = float(self.aw.ser.PhidgetHUMhum.getHumidity())
                _log.debug('Phidget HUM100x humidity received: %s', res)
                # we don't close the HUM here, but in closePhidgetAMBIENTs
                return res
            return None
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            if self.aw.ser.PhidgetHUMhum is not None:
                try:
                    self.aw.ser.PhidgetHUMhum.close()
                except Exception: # pylint: disable=broad-except
                    pass
                self.aw.ser.PhidgetHUMhum = None
            return None

    # connects to a Phidgets PRE1000, returns current pressure value and stays connected
    # NOTE: disconnected devices still physically attached can introduce signals that are not filtered by the HUB and thus
    # can disturb and even crash the HUB. Thus we keep the device channel attached as long as possible
    def PhidgetPRE1000pressure(self) -> float|None:
        _log.debug('PhidgetPRE1000pressure')
        try:
            # PRE Pressure
            if self.aw.ser.PhidgetPREpre is None:
                self.aw.ser.PhidgetPREpre = PhidgetPressureSensor()
            if not self.aw.ser.PhidgetPREpre.getAttached() and self.aw.qmc.phidgetManager is not None:
                ser, port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(
                    'PhidgetPressureSensor',
                    DeviceID.PHIDID_PRE1000,
                    remote=self.aw.qmc.phidgetRemoteFlag,
                    remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser:
                    self.aw.ser.PhidgetPREpre.setDeviceSerialNumber(ser)
                    if port is not None:
                        self.aw.ser.PhidgetPREpre.setHubPort(port)     # explicitly set the port to where the HUM is attached
                    if self.aw.qmc.phidgetRemoteFlag:
                        self.addPhidgetServer()
                    if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                        self.aw.ser.PhidgetPREpre.setIsRemote(True)
                        self.aw.ser.PhidgetPREpre.setIsLocal(False)
                    self.aw.ser.PhidgetPREpre.openWaitForAttachment(1500)
                    if self.aw.ser.PhidgetPREpre.getAttached():
                        _log.debug('Phidget PRE1000 pressure channel attached')
                        libtime.sleep(0.3)
                        # note that we do not register the attach in the aw.qmc.phidgetManager as we only support one of those devices
                    else:
                        _log.debug('Phidget PRE1000 pressure could not be attached')
            if self.aw.ser.PhidgetPREpre.getAttached():
                res = float(self.aw.ser.PhidgetPREpre.getPressure())
                _log.debug('Phidget PRE1000 pressure received: %s', res)
                # we don't close the PRE here, but in closePhidgetAMBIENTs
                return res
            return None
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            if self.aw.ser.PhidgetPREpre is not None:
                try:
                    self.aw.ser.PhidgetPREpre.close()
                except Exception: # pylint: disable=broad-except
                    pass
                self.aw.ser.PhidgetPREpre = None
            return None

############################################################################
    def openport(self) -> None:
        try:
            #open port
            if not self.SP.is_open:
                self.confport()
                #Reinitialize Arduino in case communication was interrupted
                self.SP.open()
                if self.aw.qmc.device == 212:
                    self.shinko_timer_last_state = None
                if self.aw.qmc.device == 19:
                    libtime.sleep(1) # Arduino takes about 1s after port open until it communicates, as it first restarts
                    self.ArduinoIsInitialized = 0  # Assume the Arduino has to be reinitialized
                else:
                    libtime.sleep(.1) # avoid possible hickups on startup
                if self.aw.seriallogflag:
                    settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                    self.aw.addserial('serial port opened: ' + settings)
        except Exception: # pylint: disable=broad-except
            self.SP.close()
            error = QApplication.translate('Error Message','Serial Exception:') + ' ' + QApplication.translate('Error Message','Unable to open serial port')
            self.aw.qmc.adderror(error)

    #loads configuration to ports
    def confport(self) -> None:
        self.SP.port = self.comport
        self.SP.baudrate = self.baudrate
        self.SP.bytesize = self.bytesize
        self.SP.parity = self.parity
        self.SP.stopbits = self.stopbits
        self.SP.timeout = self.timeout
        if self.platf != 'Windows':
            self.SP.exclusive = True

    def closeport(self) -> None:
        try:
            if self.SP.is_open:
                self.SP.close()
        except Exception: # pylint: disable=broad-except
            pass

    def SHINKO_ACS13A(self) -> tuple[float,float,float]:
        """Read BT and, when enabled, the Fuji Royal timer contact over CMA."""
        tx = self.aw.qmc.timeclock.elapsedMilli()
        self.COMsemaphore.acquire(1)
        try:
            if not self.SP.is_open:
                self.openport()
            if not self.SP.is_open:
                return tx,-1.,-1.
            request = pv_request(self.shinko_instrument_number)
            self.SP.reset_input_buffer()
            self.SP.write(request)
            response = self.SP.read(15)
            if self.aw.seriallogflag:
                self.aw.addserial(f'Shinko ACS-13A: Tx = {request.hex()} || Rx = {response.hex()}')
            pv = parse_pv_response(response, self.shinko_instrument_number)
            if self.shinko_timer_sync:
                try:
                    status_request = read_request('0085', self.shinko_instrument_number)
                    self.SP.reset_input_buffer()
                    self.SP.write(status_request)
                    status_response = self.SP.read(15)
                    if self.aw.seriallogflag:
                        self.aw.addserial(f'Shinko ACS-13A status: Tx = {status_request.hex()} || Rx = {status_response.hex()}')
                    active = timer_state(parse_read_response(status_response, '0085', self.shinko_instrument_number))
                    if self.shinko_timer_last_state is not None and active != self.shinko_timer_last_state:
                        self.aw.qmc.shinkoTimerStateSignal.emit(active)
                    self.shinko_timer_last_state = active
                except Exception as exc: # pylint: disable=broad-except
                    _log.debug('Shinko ACS-13A timer status read failed: %s', exc)
            return tx,-1.,pv / self.shinko_pv_divider
        except Exception as exc: # pylint: disable=broad-except
            _log.debug('Shinko ACS-13A PV read failed: %s', exc)
            return tx,-1.,-1.
        finally:
            self.COMsemaphore.release(1)

#    @pyqtSlot('QCloseEvent')
#    def closeEvent(self,_:'QCloseEvent') -> None:
#        try:
#            self.closeport()
#        except Exception: # pylint: disable=broad-except
#            pass

    @staticmethod
    def binary(n:int, digits:int = 8) -> str:
        return '{0:0>{1}}'.format(bin(n)[2:], digits) # pylint: disable=consider-using-f-string # noqa: PLE1300

    #similar to Omega HH806
    def MS6514temperature(self, retry:int=2) -> tuple[float, float]:
        r = b''
#        command = str2cmd("#0A0000NA2\r\n")  #"#0A0101NA4\r\n"
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
#                self.SP.reset_output_buffer()
#                self.SP.write(command)
                r = self.SP.read(18)
                index = -1
                if(len(r) == 18 and r[0] == 101 and r[1] == 20):  # 101="\x65"  20="\x14"
                    index = 0
                else:
                    if len(r) >= 9:
                        # find 0x65 0x14
                        for i in range(len(r)-1):
                            if(r[i] == 101 and r[i+1] == 20): # "\x65" and "\x14"
                                index = i
                                break

                    if index > 0:
                        r += self.SP.read(index)
                    else:
                        r += self.SP.read(18-1)     # maybe last character is 0x65. otherwise error.

                        if len(r) >= 9:
                            # find 0x65 0x14
                            for i in range(len(r)-1):
                                if (r[i] == 101 and r[i+1] == 20):  # "\x65" and "\x14"
                                    index = i
                                    break

                if index >= 0 and len(r) >= index+18 and r[index+16] == 13 and r[index+17] == 10:  # 13="\x0d" and  10="\x0a"
                    #convert to binary to hex string
                    # Display [5-6] [7-8]  [11]                                          [12]
                    #   T1     T1    T2    T1: OK(08), NC(40)                            T2: OK(08), NC(40)
                    #   T2     T2    T1    T2: OK(09), NC(41)                            T1: OK(08), NC(40)
                    #  T1-T2  T1-T2  T1    T1+T2: OK+(0A), OK-(8A), T1NC(42), T2NC(C2)   T1: OK(08), NC(40)
                    #  T1-T2  T1-T2  T2    T1-T2: OK+(0B), OK-(8B), T1NC(43), T2NC(C3)   T2: OK(08), NC(40)
                    s1 = hex2int(r[index+5],r[index+6])/10.
                    s2 = hex2int(r[index+7],r[index+8])/10.

                    # 64="\x40"  67="\x43" 194="\xC2" 195="\xC3"
                    if ((64 <= r[index + 11] <= 67) or (194 <= r[index + 11] <= 195)):
                        s1 = -1.

                    if r[index+12] == 64: # 64="\x40"
                        s2 = -1.

                    #return original T1 T2
                    ts1:float
                    if r[index+11] in {9, 65}: # 9="\x09" 65="\x41"
                        ts1 = s1 # pylint: disable=consider-swap-variables # Consider using tuple unpacking for swapping variables consider-swap-variables # tuple unpacking not used here to make pyright happy
                        s1 = s2
                        s2 = ts1
                    elif r[index+11] == 10: # 10="\x0a"
                        ts1 = s1
                        s1 = s2
                        s2 = s2 - ts1
                    elif r[index+11] == 138: # 138="\x8a"
                        ts1 = s1
                        s1 = s2
                        s2 = ts1 + s2
                    elif r[index+11] in {66, 194}:  # 66="\x42" and 194="\xc2"
                        s1 = s2
                        s2 = -1.
                    elif r[index+11] == 11: # 11="\x0b"
                        s1 += s2
                    elif r[index+11] == 139: # 139="\x8b"
                        s1 = s2-s1

                    #old comment: we convert the strings to integers. Divide by 10.0 (decimal position)
                    self.MS6514PrevTemp1 = float(s1)
                    self.MS6514PrevTemp2 = float(s2)
                    return s1,s2

                if retry:
                    if retry < 2:
                        self.closeport()
                        libtime.sleep(.05)
                    a,b = self.MS6514temperature(retry=retry-1)
                    return a,b
                # error but return previous temperature
                if(self.MS6514PrevTemp1 != -1 or self.MS6514PrevTemp2 != -1):
                    s1 = self.MS6514PrevTemp1
                    s2 = self.MS6514PrevTemp2
                    self.MS6514PrevTemp1 = -1
                    self.MS6514PrevTemp2 = -1
                    return s1,s2

                # error
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message','MS6514temperature(): {0} bytes received but 18 needed').format(nbytes))
                return -1,-1                                    #return something out of scope to avoid function error (expects two values)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.MS6514temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('MS6514: ' + settings + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def DT301temperature(self, retry:int=2) -> tuple[float, float]:
        data = b''
        try:
            temp = 0
            command = b'\xEC\xD0\xF3'
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.write(command)
                libtime.sleep(0.01)  # this may not be necessary but works well
                r = self.SP.read(11)
                if len(r)==11:
                    data = r
                    if len(data)==11 and data[0] == 0xfc and data[1] == 0x13 and data[10] == 0xf3:
                        for i in range(2,6):
                            temp = (temp << 4) | (data[i] & 0xf)
                        self.DT301PrevTemp = temp/10.0
                        return self.DT301PrevTemp,-1
                if retry:
                    self.SP.reset_input_buffer()
                    self.SP.reset_output_buffer()
                    libtime.sleep(.05)
                    return self.DT301temperature(retry=retry-1)
                self.closeport()
                # error but return previous temperature
                if self.DT301PrevTemp != -1:
                    s = self.DT301PrevTemp
                    self.DT301PrevTemp = -1
                    return s,0

                # error
                nbytes = len(data)
                self.aw.qmc.adderror(QApplication.translate('Error Message','DT301temperature(): {0} bytes received but 11 needed').format(nbytes))
                return -1,-1                                    #return something out of scope to avoid function error (expects two values)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.DT301temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('DT301: ' + settings + ' || Rx = ' + cmd2str(binascii.hexlify(data)))

    # if serial input is not \0 terminated standard pyserial readline returns only after the timeout
    def readline_terminated(self, eol:bytes = b'\r') -> bytes:
        leneol = len(eol)
        line = bytearray()
        while True:
            c = self.SP.read(1)
            if c:
                line += c
                if bytes(line[-leneol:]) == eol:
                    break
            else:
                break
        return bytes(line)

    def BEHMORtemperatures(self, ch1:int, ch2:int) -> tuple[float, float]:
        try:
            #### lock shared resources #####
            self.COMsemaphore.acquire(1)
            command = ''
            if not self.aw.ser.SP.is_open:
                self.aw.ser.openport()
            temps:list[float] = [-1,-1]
            if self.aw.ser.SP.is_open:
                for i,c in [(0,ch1),(1,ch2)]:
                    try:
                        command = 'gts,' + str(c) + '\r\n'
                        self.aw.ser.SP.reset_input_buffer()
                        self.aw.ser.SP.reset_output_buffer()
                        self.aw.ser.SP.write(str2cmd(command))
                        res = self.aw.ser.readline_terminated(b'\r') # .decode('utf-8', 'ignore')
                        #res = self.aw.ser.SP.readline() # takes at least the timeout period as line is not \n terminated!
                        #res = self.aw.ser.SP.read_until('\r') # takes at least the timeout period!
                        t = float(res)
                        if self.aw.qmc.mode == 'F':
                            t = fromCtoFstrict(t)
                        temps[i] = t
                        if self.aw.seriallogflag:
                            settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                            self.aw.addserial(f'Behmor: {settings} || Tx = {command} || Rx = {res!r} || Ts= {t:.2f}')
                    except Exception: # pylint: disable=broad-except
                        pass
            return temps[0],temps[1]
        except Exception as e: # pylint: disable=broad-except
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message', 'Exception:') + ' ser.BEHMORtemperatures(): {0}').format(str(e)),getattr(exc_tb, 'tb_lineno', '?'))
            self.aw.ser.closeport()
            return -1.,-1.
        finally:
            if self.COMsemaphore.available() < 1:
                self.COMsemaphore.release(1)


    def HOTTOPtemperatures(self) -> tuple[float, float]:
        try:
            if self.aw.hottop is not None:
                BT, ET, heater, main_fan = self.aw.hottop.getState()
                self.aw.qmc.hottop_HEATER = heater
                self.aw.qmc.hottop_MAIN_FAN = main_fan
                self.aw.qmc.hottop_ET = ET
                self.aw.qmc.hottop_BT = BT
                if self.aw.qmc.mode == 'F':
                    self.aw.qmc.hottop_ET = fromCtoFstrict(self.aw.qmc.hottop_ET)
                    self.aw.qmc.hottop_BT = fromCtoFstrict(self.aw.qmc.hottop_BT)
            return self.aw.qmc.hottop_BT,self.aw.qmc.hottop_ET
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HOTTOPtemperatures() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1

    #t2 and t1 from Omega HH806, HH802 or Amprobe TMD56 meter
    def HH806AUtemperature(self, retry:int=2) -> tuple[float, float]:
        command = str2cmd('#0A0000NA2\r\n')
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
                libtime.sleep(.05)
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                r = self.SP.read(16)
                if len(r) == 16 and hex2int(r[0])==62 and hex2int(r[1])==15:
                    #convert to binary to hex string
                    s1 = hex2int(r[5],r[6])/10.
                    s2 = hex2int(r[10],r[11])/10.
                    #we convert the strings to integers. Divide by 10.0 (decimal position)
                    return s1,s2
                # first try to resync data (shift to right assuming some extra bytes were appended):
                for i in range(4):
                    if len(r) > 12+i and hex2int(r[1+i])==62 and hex2int(r[2+i])==15:
                        s1 = hex2int(r[6+i],r[7+i])/10.
                        s2 = hex2int(r[11+i],r[12+i])/10.
                        return s1,s2
                if retry:
                    if retry < 2:
                        self.closeport()
                        libtime.sleep(.05)
                    a,b = self.HH806AUtemperature(retry=retry-1)
                    return a,b
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message','HH806AUtemperature(): {0} bytes received').format(nbytes))
                return -1,-1                                    #return something out of scope to avoid function error (expects two values)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HH806AUtemperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('H806: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def HH806Winit(self) -> None:
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(str2cmd('#0A0000RA6\r\n'))
                libtime.sleep(.3)
                self.SP.write(str2cmd('#0A0000RA6\r\n'))
                libtime.sleep(.3)
                self.SP.write(str2cmd('\x21\x05\x00\x58\x7E'))
                libtime.sleep(2.)
                self.HH806Winitflag = 1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HH806Winit() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                command = '#0A0000RA6\r\n #0A0000RA6\r\n \x21\x05\x00\x58\x7E'
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('H806Winit: ' + settings + ' || Tx = ' + command + ' || Rx = ')

    #UNDER WORK 806 wireless meter
    def HH806Wtemperature(self) -> tuple[float, float]:
        if self.HH806Winitflag == 0:
            self.HH806Winit()
            if self.HH806Winitflag == 0:
                self.aw.qmc.adderror(QApplication.translate('Error Message','HH806Wtemperature(): Unable to initiate device'))
                return -1,-1
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                for _ in range(27):
                    rcode = self.SP.read(1)
                    #locate first byte
                    if rcode == b'\x3d':
                        r = self.SP.read(25)
                        if len(r) == 25:
                            r1 = hex2int(r[11],r[12])/10.
                            r2 = hex2int(r[19],r[20])/10.
                            #GOOD
                            return r1,r2
            #BAD
            return -1.,-1.
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HH806Wtemperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('H806Wtemperature: ' + settings + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    # input: value x; divider d; mode m
    # returns processed value
    def processChannelData(self,x:float|None,d:int,m:str) -> float:
        if x is not None:
            res:float = x
            if res == -1:
                return -1
            # apply divider
            if d==1: # apply divider
                res = x / 10.
            elif d==2: # apply divider
                res = x / 100.

            # convert temperature scale
            if m == 'C' and self.aw.qmc.mode == 'F':
                return fromCtoFstrict(res)
            if m == 'F' and self.aw.qmc.mode == 'C':
                return fromFtoCstrict(res)
            return res
        return -1

    #returns v1,v2 from a connected S7 device
    # mode=0 to read ch1+2
    # mode=1 to read ch3+4
    # mode=2 to read ch5+6
    # mode=3 to read ch7+8
    # mode=4 to read ch9+10
    # mode=5 to read ch11+12
    def S7read(self, mode:int, force:bool = False) -> tuple[float, float]:
        # fill the S7 optimizer (if active and not forced to fetch fresh data) with data for all read requests specified in the device S7 tab using block reads
        if not force and mode == 0:
            self.aw.s7.readActiveRegisters()
        res = []
        for i in range(mode*2,mode*2+2):
            if self.aw.s7.area[i]:
                v:float|None
                if self.aw.s7.type[i] == 0:
                    v = self.aw.s7.readInt(self.aw.s7.area[i]-1,self.aw.s7.db_nr[i],self.aw.s7.start[i],force)
                elif self.aw.s7.type[i] in {1, 2}: # Type FLOAT and FLOAT2INT are read as floats, FLOAT2INT is just displayed without decimals
                    v = self.aw.s7.readFloat(self.aw.s7.area[i]-1,self.aw.s7.db_nr[i],self.aw.s7.start[i],force)
                elif self.aw.s7.readBool(self.aw.s7.area[i]-1,self.aw.s7.db_nr[i],self.aw.s7.start[i],self.aw.s7.type[i]-3,force):
                    v = 1
                else:
                    v = 0
                v = self.processChannelData(v,self.aw.s7.div[i],('C' if self.aw.s7.mode[i]==1 else ('F' if self.aw.s7.mode[i]==2 else '')))
                res.append(v)
            else:
                res.append(-1)
        return res[1], res[0]

    #returns v1,v2 from a connected MODBUS device
    # if force, do retrieve fresh readings and ignore the optimizers cached values
    def MODBUSread(self, force:bool = False) -> tuple[float, float]:
        # fill the MODBUS optimizer (if active and not an oversampling call) with data for all read requests specified in the device MODBUS tab using block reads
        if not force:
#            start = libtime.time()

            self.aw.modbus.readActiveRegisters()

#            d = libtime.time() - start
#            if self.starttime == None:
#                self.starttime = d
#            else:
#                self.starttime = (self.starttime + d) / 2
#            _log.info("PRINT perf(%s): %s", d, self.starttime)
#            # async: perf(0.0018038749694824219): 0.0019106676704397363
#            #  sync: perf(0.0010797977447509766): 0.0011015372502152787

        res:list[float] = [-1.0]*self.aw.modbus.channels

        for i in range(self.aw.modbus.channels):
            if self.aw.modbus.inputDeviceIds[i] and not force: # in force mode (second request in oversampling mode) read only first two channels (ET/BT)
                if not self.aw.modbus.optimizer or force:
                    self.aw.modbus.sleepBetween() # we start with a sleep, as it could be that just a send command happened before the semaphore was caught
                rf:float|None
                ri:int|None
                if self.aw.modbus.inputFloats[i]:
                    rf = self.aw.modbus.readFloat(
                                self.aw.modbus.inputDeviceIds[i],
                                self.aw.modbus.inputRegisters[i],
                                self.aw.modbus.inputCodes[i],
                                force)
                    if rf is not None:
                        res[i] = rf
                elif self.aw.modbus.inputFloatsAsInt[i]:
                    ri = self.aw.modbus.readInt32(
                                self.aw.modbus.inputDeviceIds[i],
                                self.aw.modbus.inputRegisters[i],
                                self.aw.modbus.inputCodes[i],
                                force,
                                signed=self.aw.modbus.inputSigned[i])
                    if ri is not None:
                        res[i] = ri
                elif self.aw.modbus.inputBCDs[i]:
                    ri = self.aw.modbus.readBCD(
                                self.aw.modbus.inputDeviceIds[i],
                                self.aw.modbus.inputRegisters[i],
                                self.aw.modbus.inputCodes[i],
                                force)
                    if ri is not None:
                        res[i] = ri
                elif self.aw.modbus.inputBCDsAsInt[i]:
                    ri = self.aw.modbus.readBCDint(
                                self.aw.modbus.inputDeviceIds[i],
                                self.aw.modbus.inputRegisters[i],
                                self.aw.modbus.inputCodes[i],
                                force)
                    if ri is not None:
                        res[i] = ri
                else:
                    ri = self.aw.modbus.readSingleRegister(
                                self.aw.modbus.inputDeviceIds[i],
                                self.aw.modbus.inputRegisters[i],
                                self.aw.modbus.inputCodes[i],
                                force,
                                signed=self.aw.modbus.inputSigned[i])
                    if ri is not None:
                        res[i] = ri
                rf = self.processChannelData(res[i],self.aw.modbus.inputDivs[i],self.aw.modbus.inputModes[i])
                res[i] = rf
        self.aw.extraMODBUStemps = res[:]
        return res[1], res[0]

    def NONEtmp(self) -> tuple[float, float]:
        dialogx = nonedevDlg(self.aw, self.aw)

        # NOT CORRECT:
        ##from sys import getsizeof  # getsizesof not reporting the full size here!
        ##print(getsizeof(dialogx)) # 192bytes using slots; 152bytes without slots;

        # # sudo -H python3 -m pip install pympler
        #from pympler import asizeof
        #print(asizeof.asizeof(dialogx)) # 2440 using slots; 2568 without using slots
        if dialogx.exec():
            try:
                ETraw = dialogx.etEdit.text().split('.')
                ET = (int(ETraw[0]) * 10)/10.
            except Exception: # pylint: disable=broad-except
                ET = -1
            try:
                BTraw = dialogx.btEdit.text().split('.')
                BT = (int(BTraw[0]) * 10)/10.
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                BT = -1
            try:
                dialogx.okButton.clicked.disconnect()
                dialogx.cancelButton.clicked.disconnect()
                QApplication.processEvents() # we ensure events concerning this dialog are processed before deletion
                try: # sip not supported on older PyQt versions (RPi!)
                    sip.delete(dialogx)
                    #print(sip.isdeleted(dialogx))
                except Exception: # pylint: disable=broad-except
                    pass
                del dialogx
            except Exception: # pylint: disable=broad-except
                pass
            return ET, BT
        try:
            dialogx.okButton.clicked.disconnect()
            dialogx.cancelButton.clicked.disconnect()
            QApplication.processEvents() # we ensure events concerning this dialog are processed before deletion
            try: # sip not supported on older PyQt versions (RPi!)
                sip.delete(dialogx)
                #print(sip.isdeleted(dialogx))
            except Exception: # pylint: disable=broad-except
                pass
            del dialogx
        except Exception: # pylint: disable=broad-except
            pass
        return -1, -1

    #reads once the id of the HH506RA meter and stores it in the serial variable self.HH506RAid.
    def HH506RAGetID(self) -> None:
        ID = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                sync:bytes|None = None
                while sync != b'Err\r\n':
                    self.SP.write(b'\r\n')
                    sync = self.SP.read(5)
                    libtime.sleep(1)
                self.SP.write(b'%000R') # zuban:ignore[unreachable]
                self.SP.flush()
                libtime.sleep(.1)
                ID = self.SP.read(5)
                if len(ID) == 5:
                    self.HH506RAid = ID[0:3].decode('utf-8')      # Assign new id to self.HH506RAid
                else:
                    nbytes = len(ID)
                    self.aw.qmc.adderror(QApplication.translate('Error Message','HH506RAGetID: {0} bytes received but 5 needed').format(nbytes))
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            self.closeport()
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HH506RAGetID() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('H506: ' + settings + ' || Rx = ' + str(ID))

    #HH506RA Device
    #returns t1,t2 from Omega HH506 meter
    def HH506RAtemperature(self, retry:int=2) -> tuple[float, float]:
        #if initial id "X" has not changed then get a new one;
        if self.HH506RAid == 'X':
            self.HH506RAGetID()                       # obtain new id one time; self.HH506RAid should not be "X" any more
            if self.HH506RAid == 'X':                 # if self.HH506RAGetID() went wrong and self.HH506RAid is still "X"
                self.aw.qmc.adderror(QApplication.translate('Error Message','HH506RAtemperature(): Unable to get id from HH506RA device '))
                return -1,-1
        command = b'#' + self.HH506RAid.encode() + b'N' # + "\r\n" this seems not to be needed
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(14)
                if len(r) != 14:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(14 - len(r))
                if len(r) == 14:
                    #we convert the hex strings to integers. Divide by 10.0 (decimal position)
                    r = r.replace(str2cmd(' '),str2cmd('0'))
                    return int(r[1:5],16)/10., int(r[7:11],16)/10.
                if retry:
                    return self.HH506RAtemperature(retry=retry-1)
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message','HH506RAtemperature(): {0} bytes received but 14 needed').format(nbytes))
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HH506RAtemperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('H506: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    # TASI TA612C
    def TA612C_temperatures(self, retry:int = 1) -> tuple[float, float]:
        del retry

        # Construct the command frame
        header:int = 0x55AA  # Header
        command:int = 0x01   # Command to start real-time sending
        frame_length:int = 0x03  # Frame length (3 bytes for the command and length)
        sum_value:int = 0x03  # Correct sum value

        # Pack the command frame
        command_frame:bytes = struct.pack('<H B B B', header, command, frame_length, sum_value)

        line:bytes = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command_frame)
                self.SP.flush()
                libtime.sleep(.1)
                # Check for response
                if self.SP.in_waiting >= 13:  # Expecting 13 bytes for the full response
                    line = self.SP.read(13)

                    # Extract the temperature data from the response
                    # Assuming temperature data starts at index 4 and is 8 bytes long (4 channels)
                    temperature_data = line[4:12]  # Adjust indices based on actual data structure

                    # Unpack the received temperature data as 16-bit integers
                    temperatures = struct.unpack('<HHHH', temperature_data)  # Assuming 4 channels of 16-bit data

                    # Convert raw temperature values to Celsius
                    T1,T2,T3,T4 = (fromCtoFstrict(temp / 10.0) if self.aw.qmc.mode == 'F' else (temp / 10.0) for temp in temperatures)  # Divide by 10 to get the correct Celsius value

                    self.aw.qmc.extraTASI_TA612C_T3 = T3
                    self.aw.qmc.extraTASI_TA612C_T4 = T4

                    return T1, T2

                nbytes = len(line)
                error = QApplication.translate('Error Message','TA612C(): {0} bytes received but 13 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                self.aw.qmc.adderror(timez + ' ' + error)
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' TA612C() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('TA612C: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command_frame)) + ' || Rx = ' + cmd2str(binascii.hexlify(line)))

    def CENTER302temperature(self,retry:int = 2) -> tuple[float, float]:
        import binascii
        command = str2cmd('\x41')
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(7)                                   #NOTE: different
                if len(r) != 7:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(7 - len(r))
                if len(r) == 7:
                    #DECIMAL POINT
                    #if bit 2 of byte 3 = 1 then T1 = ####      (don't divide by 10)
                    #if bit 2 of byte 3 = 0 then T1 = ###.#     ( / by 10)
                    #extract bit 2, and bit 5 of BYTE 3
                    b3bin = self.binary(r[2])              #bit"[7][6][5][4][3][2][1][0]"
                    bit2 = b3bin[5]
                    #extract T1
                    B34 = cmd2str(binascii.hexlify(r[3:5])) # select byte 3 and 4
                    T1 = float(B34) if B34[0].isdigit() else float(B34[1:])
                    #check decimal point
                    if bit2 == '0':
                        T1 /= 10.
                    return T1,0
                if retry:
                    return self.CENTER302temperature(retry=retry-1)
                nbytes = len(r)
                error = QApplication.translate('Error Message','CENTER302temperature(): {0} bytes received but 7 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                self.aw.qmc.adderror(timez + ' ' + error)
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' CENTER302temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('CENTER302: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def CENTER303temperature(self,retry:int = 2) -> tuple[float, float]:
        import binascii
        command = str2cmd('\x41')
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(8) #NOTE: different to CENTER306
                if len(r) != 8:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(8 - len(r))
                if len(r) == 8:
                    #DECIMAL POINT
                    #if bit 2 of byte 3 = 1 then T1 = ####      (don't divide by 10)
                    #if bit 2 of byte 3 = 0 then T1 = ###.#     ( / by 10)
                    #if bit 5 of byte 3 = 1 then T2 = ####
                    #if bit 5 of byte 3 = 0 then T2 = ###.#
                    #extract bit 2, and bit 5 of BYTE 3
                    b3bin = self.binary(r[2])              #bit"[7][6][5][4][3][2][1][0]"
                    bit2 = b3bin[5]
                    bit5 = b3bin[2]
                    #extract T1
                    B34 = cmd2str(binascii.hexlify(r[3:5])) # select byte 3 and 4
                    T1 = float(B34) if B34[0].isdigit() else float(B34[1:])
                    #extract T2
                    B56 = cmd2str(binascii.hexlify(r[5:7])) # select byte 5 and 6; NOTE: different to CENTER303
                    T2 = float(B56) if B56[0].isdigit() else float(B56[1:])
                    #check decimal point
                    if bit2 == '0':
                        T1 /= 10.
                    if bit5 == '0':
                        T2 /= 10.
                    return T1,T2
                if retry:
                    return self.CENTER303temperature(retry=retry-1)
                nbytes = len(r)
                error = QApplication.translate('Error Message','CENTER303temperature(): {0} bytes received but 8 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                self.aw.qmc.adderror(timez + ' ' + error)
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' CENTER303temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('CENTER303: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def VOLTCRAFTPL125T2temperature(self,retry:int = 2) -> tuple[float, float]:
        command = bytearray([244, 255, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(26)
                if len(r) != 26:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(26 - len(r))
                if len(r) == 26 and hex2int(r[0],r[1]) == 43605: # filter out bad/strange data
                    #extract T1
                    T1 = hex2int(r[19],r[18])/10. # select byte 19 and 18
                    #extract T2
                    T2 = hex2int(r[21],r[20])/10.# select byte 21 and 20
                    return T1,T2
                if retry:
                    libtime.sleep(.05)
                    return self.VOLTCRAFTPL125T2temperature(retry=retry-1)
                nbytes = len(r)
                error = QApplication.translate('Error Message','VOLTCRAFTPL125T2temperature(): {0} bytes received but 26 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                _,_, exc_tb = sys.exc_info()
                self.aw.qmc.adderror(timez + ' ' + error)
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' VOLTCRAFTPL125T2temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('VOLTCRAFTPL125T2: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def VOLTCRAFTPL125T4temperature(self,retry:int = 2) -> tuple[float, float]:
        command = bytearray([244, 255, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        r = b''
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(26)
                if len(r) != 26:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(26 - len(r))
                if len(r) == 26 and hex2int(r[0],r[1]) == 43605: # filter out bad/strange data
                    self.aw.qmc.extraPL125T4TX = self.aw.qmc.timeclock.elapsedMilli()
                    #extract T1
                    T1 = hex2int(r[23],r[22])/10.# select byte 23 and 22
                    #extract T2
                    T2 = hex2int(r[25],r[24])/10.# select byte 25 and 24
                    self.aw.qmc.extraPL125T4T4 = hex2int(r[21],r[20])/10.# select byte 21 and 20
                    self.aw.qmc.extraPL125T4T3 = hex2int(r[19],r[18])/10. # select byte 19 and 18
                    return T1,T2
                if retry:
                    libtime.sleep(.05)
                    return self.VOLTCRAFTPL125T4temperature(retry=retry-1)
                nbytes = len(r)
                error = QApplication.translate('Error Message','VOLTCRAFTPL125T4temperature(): {0} bytes received but 26 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                _,_, exc_tb = sys.exc_info()
                self.aw.qmc.adderror(timez + ' ' + error)
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' VOLTCRAFTPL125T4temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('VOLTCRAFTPL125T4: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))


    def CENTER306temperature(self,retry:int = 2) -> tuple[float, float]:
        import binascii
        r = b''
        command = str2cmd('\x41')
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(10) #NOTE: different to CENTER303
                if len(r) != 10:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(10 - len(r))
                if len(r) == 10:
                    #DECIMAL POINT
                    #if bit 2 of byte 3 = 1 then T1 = ####      (don't divide by 10)
                    #if bit 2 of byte 3 = 0 then T1 = ###.#     ( / by 10)
                    #if bit 5 of byte 3 = 1 then T2 = ####
                    #if bit 5 of byte 3 = 0 then T2 = ###.#
                    #extract bit 2, and bit 5 of BYTE 3
                    b3bin = self.binary(r[2])          #bits string order "[7][6][5][4][3][2][1][0]"
                    bit2 = b3bin[5]
                    bit5 = b3bin[2]
                    #extract T1
                    B34 = cmd2str(binascii.hexlify(r[3:5])) # select byte 3 and 4
                    T1 = float(B34) if B34[0].isdigit() else float(B34[1:])
                    #extract T2
                    B78 = cmd2str(binascii.hexlify(r[7:9])) # select byte 7 and 9; NOTE: different to CENTER303
                    T2 = float(B78) if B78[0].isdigit() else float(B78[1:])
                    #check decimal point
                    if bit2 == '0':
                        T1 /= 10.
                    if bit5 == '0':
                        T2 /= 10.
                    return T1,T2
                if retry:
                    return self.CENTER306temperature(retry=retry-1)
                nbytes = len(r)
                error = QApplication.translate('Error Message','CENTER306temperature(): {0} bytes received but 10 needed').format(nbytes)
                timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
                _,_, exc_tb = sys.exc_info()
                self.aw.qmc.adderror(timez + ' ' + error,getattr(exc_tb, 'tb_lineno', '?'))
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' CENTER306temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('CENTER306: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def CENTER309temperature(self, retry:int = 1) -> tuple[float, float]:
        ##    command = "\x4B" returns 4 bytes . Model number.
        ##    command = "\x48" simulates HOLD button
        ##    command = "\x4D" simulates MAX/MIN button
        ##    command = "\x4E" simulates EXIT MAX/MIN button
        ##    command = "\x52" simulates TIME button
        ##    command = "\x43" simulates C/F button
        ##    command = "\x55" dump all memory
        ##    command = "\x50" Load recorded data
        ##    command = "\x41" returns 45 bytes (8x5 + 5 = 45) as follows:
        ##
        ##    "\x02\x80\xUU\xUU\xUU\xUU\xUU\xAA"  \x80 means "Celsi" (if \x00 then "Faren") UUs unknown
        ##    "\xAA\xBB\xBB\xCC\xCC\xDD\xDD\x00"  Temprerature T1 = AAAA, T2=BBBB, T3= CCCC, T4 = DDDD
        ##    "\x00\x00\x00\x00\x00\x00\x00\x00"  unknown (possible data containers but found empty)
        ##    "\x00\x00\x00\x00\x00\x00\x00\x00"  unknown
        ##    "\x00\x00\x00\x00\x00\x00\x00\x00"  unknown
        ##    "\x00\x00\x00\x0E\x03"              The byte r[43] \x0E changes depending on what thermocouple(s) are connected.
        ##                                        If T1 thermocouple connected alone, then r[43]  = \x0E = 14
        ##                                        If T2 thermocouple connected alone, then r[43]  = \x0D = 13
        ##                                        If T1 + T2 thermocouples connected, then r[43]  = \x0C = 12
        ##                                        If T3 thermocouple connected alone, then r[43]  = \x0B = 11
        ##                                        If T4 thermocouple connected alone, then r[43]  = \x07 = 7
        ##                                        Note: Print r[43] if you want to find other connect-combinations
        ##                                        THIS ONLY WORKS WHEN TEMPERATURE < 200. If T >= 200 r[43] changes
        r = b''
        command = str2cmd('\x41')
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.aw.qmc.extra309TX = self.aw.qmc.timeclock.elapsedMilli()
                self.SP.reset_output_buffer()
                self.SP.reset_input_buffer()
                self.SP.write(command)
                self.SP.flush()
                libtime.sleep(.1)
                r = self.SP.read(45)
                # the device needs 0.1 too answer a request for temperature data
                # and delivers a reading maximally every 0.4sec, however,
                # readings are internally updated within the instrument only at a rate of about every 3sec thus Artisan should not sample faster than every 3sec
                if len(r) != 45:
                    # we did not receive all data yet, let's wait a little longer and try to fetch the missing part
                    libtime.sleep(0.05)
                    r = r + self.SP.read(45 - len(r))
                if len(r) == 45:
                    T1 = T2 = T3 = T4 = -1.
                    try:
                        T1 = hex2int(r[7],r[8])/10.
                    except Exception: # pylint: disable=broad-except
                        pass
                    try:
                        T2 = hex2int(r[9],r[10])/10.
                    except Exception: # pylint: disable=broad-except
                        pass
                    try:
                        T3 = hex2int(r[11],r[12])/10.
                    except Exception: # pylint: disable=broad-except
                        pass
                    try:
                        T4 = hex2int(r[13],r[14])/10.
                    except Exception: # pylint: disable=broad-except
                        pass
                    #save these variables if using T3 and T4
                    self.aw.qmc.extra309T3 = T3
                    self.aw.qmc.extra309T4 = T4
                    return T1,T2
                if retry:
                    return self.CENTER309temperature(retry=retry-1)
                nbytes = len(r)
                self.aw.qmc.adderror(QApplication.translate('Error Message','CENTER309temperature(): {0} bytes received but 45 needed').format(nbytes))
                return -1,-1
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' CENTER309temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            self.closeport()
            return -1,-1
        finally:
            #note: logged chars should be unicode not binary
            if self.aw.seriallogflag:
                import binascii
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('CENTER309: ' + settings + ' || Tx = ' + cmd2str(binascii.hexlify(command)) + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

#---

    def addPhidgetServer(self) -> None:
        if not self.aw.qmc.phidgetServerAdded:
            from Phidget22.Net import Net as PhidgetNetwork
            PhidgetNetwork.addServer('PhidgetServer',self.aw.qmc.phidgetServerID,self.aw.qmc.phidgetPort,self.aw.qmc.phidgetPassword,0)
            self.aw.qmc.phidgetServerAdded = True

    def removePhidgetServer(self) -> None:
        if self.aw.qmc.phidgetServerAdded:
            from Phidget22.Net import Net as PhidgetNetwork
            PhidgetNetwork.removeServer('PhidgetServer')
            self.aw.qmc.phidgetServerAdded = False

#---

    def phidget1045TemperatureChanged(self,_:'TemperatureSensor' , t:float) -> None:
        try:
            #### lock shared resources #####
            self.Phidget1045semaphore.acquire(1)
            self.Phidget1045values.append((t, self.aw.qmc.timeclock.elapsedMilli()))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        finally:
            if self.Phidget1045semaphore.available() < 1:
                self.Phidget1045semaphore.release(1)

    # applies given emissivity to the IR temperature value assuming the given ambient temperature
    @staticmethod
    def IRtemp(emissivity:float, temp:float, ambient:float) -> float:
        return (temp - ambient) * emissivity + ambient

    def configure1045(self) -> None:
        self.Phidget1045values = []
        self.Phidget1045lastvalue = -1
        self.Phidget1045tempIRavg = None
        if self.PhidgetIRSensor is not None:
            try:
                if self.aw.qmc.phidget1045_async:
                    self.PhidgetIRSensor.setTemperatureChangeTrigger(self.aw.qmc.phidget1045_changeTrigger)
                else:
                    self.PhidgetIRSensor.setTemperatureChangeTrigger(0)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            try:
                if self.aw.qmc.phidget1045_async:
                    self.PhidgetIRSensor.setOnTemperatureChangeHandler(self.phidget1045TemperatureChanged)
                else:
                    self.PhidgetIRSensor.setOnTemperatureChangeHandler(None)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            # set rate
            try:
                self.PhidgetIRSensor.setDataInterval(self.aw.qmc.phidget1045_dataRate)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def configureOneTC(self) -> None:
        self.Phidget1045values = []
        self.Phidget1045lastvalue = -1
        if self.PhidgetIRSensor is not None:
            try:
                self.PhidgetIRSensor.setThermocoupleType(PHIDGET_THERMOCOUPLE_TYPE(self.aw.qmc.phidget1048_types[0]))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            if self.aw.qmc.phidget1048_async[0]:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(self.aw.qmc.phidget1048_changeTriggers[0])
            else:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(0)
            if self.aw.qmc.phidget1048_async[0]:
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(self.phidget1045TemperatureChanged)
            else:
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(None)
            # set rate
            try:
                self.PhidgetIRSensor.setDataInterval(self.aw.qmc.phidget1048_dataRate)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def configureOneRTD(self) -> None:
        self.Phidget1045values = []
        self.Phidget1045lastvalue = -1
        if self.PhidgetIRSensor is not None:
            try:
                self.PhidgetIRSensor.setRTDType(PHIDGET_RTD_TYPE(self.aw.qmc.phidget1200_formula))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            try:
                self.PhidgetIRSensor.setRTDWireSetup(PHIDGET_RTD_WIRE(self.aw.qmc.phidget1200_wire))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            if self.aw.qmc.phidget1200_async:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(self.aw.qmc.phidget1200_changeTrigger)
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(self.phidget1045TemperatureChanged)
            else:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(0)
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(None)
            # set rate
            try:
                self.PhidgetIRSensor.setDataInterval(max(self.PhidgetIRSensor.getMinDataInterval(),self.aw.qmc.phidget1200_dataRate))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def configureOneRTD_2(self) -> None:
        self.Phidget1045values = []
        self.Phidget1045lastvalue = -1
        if self.PhidgetIRSensor is not None:
            try:
                self.PhidgetIRSensor.setRTDType(PHIDGET_RTD_TYPE(self.aw.qmc.phidget1200_2_formula))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            try:
                self.PhidgetIRSensor.setRTDWireSetup(PHIDGET_RTD_WIRE(self.aw.qmc.phidget1200_2_wire))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            if self.aw.qmc.phidget1200_async:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(self.aw.qmc.phidget1200_2_changeTrigger)
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(self.phidget1045TemperatureChanged)
            else:
                self.PhidgetIRSensor.setTemperatureChangeTrigger(0)
                self.PhidgetIRSensor.setOnTemperatureChangeHandler(None)
            # set rate
            try:
                self.PhidgetIRSensor.setDataInterval(self.aw.qmc.phidget1200_2_dataRate)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def phidget1045attached(self,serial:int, port:int|None, deviceType:int, alternative_conf:bool = False) -> None:
        _log.debug('phidget1045attached(%s,%s,%s,%s)',serial,port,deviceType,alternative_conf)
        try:
            if self.aw.qmc.phidgetManager is not None:
                self.aw.qmc.phidgetManager.reserveSerialPort(serial,port,0,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if deviceType not in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                    self.aw.qmc.phidgetManager.reserveSerialPort(serial,port,1,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if deviceType == DeviceID.PHIDID_1045:
                    self.configure1045()
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor IR attached'))
                elif deviceType == DeviceID.PHIDID_1051:
                    self.configureOneTC()
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor 1-input attached'))
                elif deviceType == DeviceID.PHIDID_TMP1100:
                    self.configureOneTC()
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Isolated Thermocouple 1-input attached'))
                elif deviceType in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                    if alternative_conf:
                        self.configureOneRTD_2()
                    else:
                        self.configureOneRTD()
                    self.aw.sendmessage(QApplication.translate('Message','Phidget VINT RTD 1-input attached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def phidget1045detached(self, serial:int, port:int|None, deviceType:int) -> None:
        _log.debug('phidget1045detached(%s,%s,%s)',serial,port,deviceType)
        try:
            if self.aw.qmc.phidgetManager is not None:
                self.aw.qmc.phidgetManager.releaseSerialPort(serial,port,0,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if deviceType not in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                    self.aw.qmc.phidgetManager.releaseSerialPort(serial,port,1,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if deviceType == DeviceID.PHIDID_1045:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor IR detached'))
                elif deviceType == DeviceID.PHIDID_1051:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor 1-input detached'))
                elif deviceType == DeviceID.PHIDID_TMP1100:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Isolated Thermocouple 1-input detached'))
                elif deviceType in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget VINT RTD 1-input detached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    # this one is reused for the 1045 (IR), the 1051 (1xTC), TMP1100 (1xTC), and TMP1200/TMP1202 (1xRTD)
    # if alternative_conf is set, the second configuration for the TMP1200/TMP1202 module is used
    def PHIDGET1045temperature(self, deviceType:int=32,#=DeviceID.PHIDID_1045,
            retry:bool = True, alternative_conf:bool = False) -> tuple[float, float]:
        try:
            if self.PhidgetIRSensor is None and self.aw.qmc.phidgetManager is not None:
                ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetTemperatureSensor',deviceType,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is not None:
                    self.PhidgetIRSensor = PhidgetTemperatureSensor()
                    if deviceType in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                        self.PhidgetIRSensorIC = None # the TMP1200/TMP1202 does not has an internal temperature sensor
                    else:
                        self.PhidgetIRSensorIC = PhidgetTemperatureSensor()
                    try:
                        self.PhidgetIRSensor.setOnAttachHandler(lambda _:self.phidget1045attached(ser,port,deviceType,alternative_conf))
                        self.PhidgetIRSensor.setOnDetachHandler(lambda _:self.phidget1045detached(ser,port,deviceType))
                        if self.aw.qmc.phidgetRemoteFlag:
                            self.addPhidgetServer()
                        if port is not None:
                            self.PhidgetIRSensor.setHubPort(port)
                            if self.PhidgetIRSensorIC is not None and deviceType not in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                                self.PhidgetIRSensorIC.setHubPort(port)
                        self.PhidgetIRSensor.setDeviceSerialNumber(ser)
                        self.PhidgetIRSensor.setChannel(0) # attached to the IR channel
                        try:
                            if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                                self.PhidgetIRSensor.setIsRemote(True)
                                self.PhidgetIRSensor.setIsLocal(False)
                            self.PhidgetIRSensor.open() #.openWaitForAttachment(timeout) # wait attach for the TMP1200 takes about 1sec on USB
                        except Exception: # pylint: disable=broad-except
                            pass
                        if self.PhidgetIRSensorIC is not None and deviceType not in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                            self.PhidgetIRSensorIC.setDeviceSerialNumber(ser)
                            self.PhidgetIRSensorIC.setChannel(1) # attached to the IC channel
                            if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                                self.PhidgetIRSensorIC.setIsRemote(True)
                                self.PhidgetIRSensorIC.setIsLocal(False)
                            try:
                                self.PhidgetIRSensorIC.open() #.openWaitForAttachment(timeout)
                            except Exception: # pylint: disable=broad-except
                                pass
                        # we need to give this device a bit time to attach, otherwise it will be considered for another Artisan channel of the same type
                        if self.aw.qmc.phidgetRemoteOnlyFlag:
                            libtime.sleep(.8)
                        else:
                            libtime.sleep(.5)
                    except Exception as ex: # pylint: disable=broad-except
                        _log.exception(ex)
                        _, _, exc_tb = sys.exc_info()
                        self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' PHIDGET1045temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
                        try:
                            if self.PhidgetIRSensor.getAttached():
                                self.PhidgetIRSensor.close()
                            if self.PhidgetIRSensorIC is not None and self.PhidgetIRSensorIC.getAttached():
                                self.PhidgetIRSensorIC.close()
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.PhidgetIRSensor = None
                        self.Phidget1045values = []
                        self.Phidget1045lastvalue = -1
                        self.PhidgetIRSensorIC = None
                        self.Phidget1045tempIRavg = None
            if self.PhidgetIRSensor is not None and self.PhidgetIRSensor.getAttached():
                res:float = -1
                ambient:float = -1
                probe:float = -1
                try:
                    if (deviceType == DeviceID.PHIDID_1045 and self.aw.qmc.phidget1045_async) or \
                        (deviceType in [DeviceID.PHIDID_1051,DeviceID.PHIDID_TMP1100] and self.aw.qmc.phidget1048_async[0]) or \
                        (deviceType in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}
                            and ((alternative_conf and self.aw.qmc.phidget1200_2_async) or self.aw.qmc.phidget1200_async)):
                        async_res:float|None = None
                        try:
                            #### lock shared resources #####
                            self.Phidget1045semaphore.acquire(1)
                            now = self.aw.qmc.timeclock.elapsedMilli()
                            start_of_interval = now-self.aw.qmc.delay/1000
                            # 1. just consider async readings taken within the previous sampling interval
                            # and associate them with the (arrival) time since the begin of that interval
                            valid_readings = [(r,t) for (r,t) in self.Phidget1045values if t > start_of_interval]
                            if len(valid_readings) > 0:

                                # 2. calculate the value

#                                # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                                readings = numpy.array([r for (r,_) in valid_readings])
                                times = numpy.array([t for (_,t) in valid_readings])

                                # average by calculating the weighted median
                                import wquantiles # type: ignore[import-untyped]
                                async_res = float(wquantiles.median(readings, times)) # type:ignore[arg-type, unused-ignore] # pyright: ignore[reportArgumentType]

#                                # alternative to the use of the median is to use a polyfit
#                                with warnings.catch_warnings():
#                                    warnings.simplefilter('ignore')
#                                    # using stable polyfit from numpy polyfit module
#                                    if len(readings)>1:
#                                        LS_fit = numpy.polynomial.polynomial.polyfit(times, readings, 1)
#                                        tx = (valid_readings[-2][1] + valid_readings[-1][1])/2.0
#                                        async_res = LS_fit[1]*tx+LS_fit[0]
#                                    else:
#                                        async_res = readings[-1]

                                # 3. consume old readings
                                self.Phidget1045values = []
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                            self.Phidget1045values = []
                        finally:
                            if self.Phidget1045semaphore.available() < 1:
                                self.Phidget1045semaphore.release(1)
                        if async_res is None:
                            if self.Phidget1045lastvalue == -1: # there is no last value yet, we take a sync value
                                probe = self.PhidgetIRSensor.getTemperature()
                                self.Phidget1045lastvalue = self.PhidgetIRSensor.getTemperature()
                            else:
                                probe = self.Phidget1045lastvalue
                        else:
                            self.Phidget1045lastvalue = async_res
                            probe = async_res
                    else:
                        probe = self.PhidgetIRSensor.getTemperature()
                    if self.aw.qmc.mode == 'F':
                        probe = fromCtoFstrict(probe)
                    res = probe
                except PhidgetException:
                    pass # the value might be still unknown. This can happen right after attach.
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                if res != -1:
                    try:
                        if self.PhidgetIRSensorIC is not None and self.PhidgetIRSensorIC.getAttached():
                            ambient = self.PhidgetIRSensorIC.getTemperature()
                            # we heavily average this ambient temperature IC readings not to introduce additional noise via emissivity calc to the IR reading
                            if self.Phidget1045tempIRavg is None:
                                self.Phidget1045tempIRavg = ambient
                            else:
                                self.Phidget1045tempIRavg = (20*self.Phidget1045tempIRavg + ambient) / 21.0
                                ambient = self.Phidget1045tempIRavg
                            if self.aw.qmc.mode == 'F':
                                ambient = fromCtoFstrict(ambient)
                    except PhidgetException:
                        pass # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    if deviceType in {DeviceID.PHIDID_TMP1200, DeviceID.PHIDID_TMP1202}:
                        ambient = res
                    if ambient == -1:
                        return -1,-1
                    if deviceType == DeviceID.PHIDID_1045:
                        return self.IRtemp(self.aw.qmc.phidget1045_emissivity,res,ambient), ambient
                    return res, ambient
            if retry:
                libtime.sleep(0.1)
                return self.PHIDGET1045temperature(deviceType,retry=False,alternative_conf=alternative_conf)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            try:
                if self.PhidgetIRSensor and self.PhidgetIRSensor.getAttached():
                    self.PhidgetIRSensor.close()
                if self.PhidgetIRSensorIC and self.PhidgetIRSensorIC.getAttached():
                    self.PhidgetIRSensorIC.close()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            self.PhidgetIRSensor = None
            self.Phidget1045values = []
            self.Phidget1045lastvalue = -1
            self.PhidgetIRSensorIC = None
            self.Phidget1045tempIRavg = None
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' PHIDGET1045temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1, -1

#----

    def phidget1048TemperatureChanged(self, t:float, channel:int) -> None:
        try:
            #### lock shared resources #####
            self.Phidget1048semaphores[channel].acquire(1)
            self.Phidget1048values[channel].append((t,libtime.time()))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        finally:
            if self.Phidget1048semaphores[channel].available() < 1:
                self.Phidget1048semaphores[channel].release(1)

    def phidget1048getSensorReading(self, channel:int, idx:int) -> float:
        if self.aw.qmc.phidget1048_async[channel]:
            res:float|None = None
            try:
                #### lock shared resources #####
                self.Phidget1048semaphores[channel].acquire(1)

                now = libtime.time()
                start_of_interval = now-self.aw.qmc.delay/1000
                # 1. just consider async readings taken within the previous sampling interval
                # and associate them with the (arrival) time since the begin of that interval
                valid_readings = [(r,t - start_of_interval) for (r,t) in self.Phidget1048values[channel] if t > start_of_interval]
                if len(valid_readings) > 0:
                    # 2. calculate the value
                    # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                    readings = [r for (r,t) in valid_readings]
                    weights = [t for (r,t) in valid_readings]
                    import wquantiles
                    res = float(wquantiles.median(numpy.array(readings),numpy.array(weights))) # type:ignore[arg-type, unused-ignore] # pyright: ignore[reportArgumentType]
#                    res = numpy.median(numpy.array(readings))
                    # 3. consume old readings
                    self.Phidget1048values[channel] = []

#                if len(self.Phidget1048values[channel]) > 0:
##                    res = numpy.average(self.Phidget1048values[channel])
#                    res = numpy.median(self.Phidget1048values[channel])
#
##                    data = self.Phidget1048values[channel]
##                    data_mean, data_std = numpy.mean(data), numpy.std(data)
##                    if data_std > 0:
##                        cut_off = data_std * 0.9
##                        lower, upper = data_mean - cut_off, data_mean + cut_off
##                        outliers_removed = [x for x in data if x > lower and x < upper]
##                        if len(outliers_removed) < 3:
##                            outliers_removed = data
##                    else:
##                        outliers_removed = data
##                    res = numpy.average(outliers_removed)
#
#                    self.Phidget1048values[channel] = self.Phidget1048values[channel][-round((self.aw.qmc.delay/self.aw.qmc.phidget1048_dataRate)):]
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                self.Phidget1048values[channel] = []
            finally:
                if self.Phidget1048semaphores[channel].available() < 1:
                    self.Phidget1048semaphores[channel].release(1)
            if res is None:
                if self.PhidgetTemperatureSensor is not None and self.Phidget1048lastvalues[channel] == -1: # there is no last value yet, we take a sync value
                    temp_sensor:PhidgetTemperatureSensor = self.PhidgetTemperatureSensor[idx]
                    assert isinstance(temp_sensor, PhidgetTemperatureSensor)
                    r = float(temp_sensor.getTemperature())
                    self.Phidget1048lastvalues[channel] = r
                    return r
                return float(self.Phidget1048lastvalues[channel]) # return the previous result
            self.Phidget1048lastvalues[channel] = res
            return res
        if self.PhidgetTemperatureSensor is None:
            return -1
        sensor:PhidgetTemperatureSensor = self.PhidgetTemperatureSensor[idx] # type:ignore[no-any-unimported,unused-ignore]
        return float(sensor.getTemperature())

    # each channel is configured separately
    def configure1048(self, idx:int) -> None:
        if self.PhidgetTemperatureSensor is not None and len(self.PhidgetTemperatureSensor) > idx:
            # reset async values
            channel:int = self.PhidgetTemperatureSensor[idx].getChannel()
            if channel < 4: # the ambient temperature sensor does not need to be configured
                # set probe type
                self.PhidgetTemperatureSensor[idx].setThermocoupleType(PHIDGET_THERMOCOUPLE_TYPE(self.aw.qmc.phidget1048_types[channel]))
                # set rate
                try:
                    self.PhidgetTemperatureSensor[idx].setDataInterval(self.aw.qmc.phidget1048_dataRate)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                # set change trigger
                try:
                    if self.aw.qmc.phidget1048_async[channel]:
                        self.PhidgetTemperatureSensor[idx].setTemperatureChangeTrigger(self.aw.qmc.phidget1048_changeTriggers[channel])
                        self.PhidgetTemperatureSensor[idx].setOnTemperatureChangeHandler(lambda _,t: self.phidget1048TemperatureChanged(t,channel)) # pyright:ignore[reportUnknownArgumentType]
                    else:
                        self.PhidgetTemperatureSensor[idx].setTemperatureChangeTrigger(0)
                        self.PhidgetTemperatureSensor[idx].setOnTemperatureChangeHandler(None)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                self.Phidget1048values[channel] = []
                self.Phidget1048lastvalues[channel] = -1

    def phidget1048attached(self, serial:int, port:int|None, deviceType:int, idx:int) -> None:
        _log.debug('phidget1048attached(%s,%s,%s,%s)',serial,port,deviceType,idx)
        try:
            self.configure1048(idx)
            channel:int
            if self.PhidgetTemperatureSensor is not None and len(self.PhidgetTemperatureSensor) > idx and self.aw.qmc.phidgetManager is not None:
                channel = self.PhidgetTemperatureSensor[idx].getChannel()
                self.aw.qmc.phidgetManager.reserveSerialPort(serial,port,channel,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor 4-input attached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def phidget1048detached(self, serial:int, port:int|None, deviceType:int, idx:int) -> None:
        _log.debug('phidget1048detached(%s,%s,%s,%s)',serial,port,deviceType,idx)
        try:
            if self.PhidgetTemperatureSensor is not None and len(self.PhidgetTemperatureSensor) > idx and self.aw.qmc.phidgetManager is not None:
                channel:int = self.PhidgetTemperatureSensor[idx].getChannel()
                self.aw.qmc.phidgetManager.releaseSerialPort(serial,port,channel,'PhidgetTemperatureSensor',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    self.aw.sendmessage(QApplication.translate('Message','Phidget Temperature Sensor 4-input detached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    # mode = 0 for probe 1 and 2; mode = 1 for probe 3 and 4; mode 2 for Ambient Temperature
    # works for the 4xTC USB_Phidget 1048 and the 4xTC VINT Phidget TMP1101
    def PHIDGET1048temperature(self, deviceType:int = 26, #='DeviceID.PHIDID_1048',
            mode:int = 0, retry:bool = True) -> tuple[float, float]:
        try:
            if not self.PhidgetTemperatureSensor and self.aw.qmc.phidgetManager is not None:
                ser = None
                port = None
                if mode == 0:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetTemperatureSensor',deviceType,0,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                # in all other cases, we check for existing serial/port pairs from attaching the main channels 1+2 of the device
                elif mode == 1:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetTemperatureSensor',deviceType,2,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                elif mode == 2:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetTemperatureSensor',deviceType,4,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is not None:
                    self.PhidgetTemperatureSensor = [PhidgetTemperatureSensor()]
                    if mode != 2:
                        self.PhidgetTemperatureSensor.append(PhidgetTemperatureSensor())
                    try:
                        self.PhidgetTemperatureSensor[0].setOnAttachHandler(lambda _:self.phidget1048attached(ser,port,deviceType,0))
                        self.PhidgetTemperatureSensor[0].setOnDetachHandler(lambda _:self.phidget1048detached(ser,port,deviceType,0))
                        if mode != 2:
                            self.PhidgetTemperatureSensor[1].setOnAttachHandler(lambda _:self.phidget1048attached(ser,port,deviceType,1))
                            self.PhidgetTemperatureSensor[1].setOnDetachHandler(lambda _:self.phidget1048detached(ser,port,deviceType,1))
                        if self.aw.qmc.phidgetRemoteFlag:
                            self.addPhidgetServer()
                        if port is not None:
                            self.PhidgetTemperatureSensor[0].setHubPort(port)
                            if mode != 2:
                                self.PhidgetTemperatureSensor[1].setHubPort(port)
                        self.PhidgetTemperatureSensor[0].setDeviceSerialNumber(ser)
                        self.PhidgetTemperatureSensor[0].setChannel(mode*2)
                        if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                            self.PhidgetTemperatureSensor[0].setIsRemote(True)
                            self.PhidgetTemperatureSensor[0].setIsLocal(False)
                        try:
                            self.PhidgetTemperatureSensor[0].open() #.openWaitForAttachment(timeout)
                        except Exception: # pylint: disable=broad-except
                            pass
                        if mode != 2:
                            self.PhidgetTemperatureSensor[1].setDeviceSerialNumber(ser)
                            self.PhidgetTemperatureSensor[1].setChannel(mode*2 + 1)
                            if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                                self.PhidgetTemperatureSensor[1].setIsRemote(True)
                                self.PhidgetTemperatureSensor[1].setIsLocal(False)
                            try:
                                self.PhidgetTemperatureSensor[1].open() # .openWaitForAttachment(timeout)
                            except Exception: # pylint: disable=broad-except
                                pass
                        # we need to give this device a bit time to attach, otherwise it will be considered for another Artisan channel of the same type
                        if self.aw.qmc.phidgetRemoteOnlyFlag:
                            libtime.sleep(.8)
                        else:
                            libtime.sleep(.5)
                    except Exception as ex: # pylint: disable=broad-except
                        _log.exception(ex)
                        #_, _, exc_tb = sys.exc_info()
                        #self.aw.qmc.adderror((QApplication.translate("Error Message","Exception:") + " PHIDGET1048temperature() {0}").format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
                        try:
                            if self.PhidgetTemperatureSensor and self.PhidgetTemperatureSensor[0].getAttached():
                                self.PhidgetTemperatureSensor[0].close()
                            if mode != 2 and self.PhidgetTemperatureSensor and len(self.PhidgetTemperatureSensor)> 1 and self.PhidgetTemperatureSensor[1].getAttached():
                                self.PhidgetTemperatureSensor[1].close()
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                        self.Phidget1048values = [[],[],[],[]]
                        self.Phidget1048lastvalues = [-1.0]*4
                        self.PhidgetTemperatureSensor = None
            if self.PhidgetTemperatureSensor and ((mode == 2) or (len(self.PhidgetTemperatureSensor)>1 and self.PhidgetTemperatureSensor[0].getAttached() and self.PhidgetTemperatureSensor[1].getAttached())):
                # now just harvest both temps (or one in case type is 2)
                if mode in {0, 1}:
                    probe1:float = -1.
                    probe2:float = -1.
                    try:
                        probe1 = self.phidget1048getSensorReading(mode*2,0)
                        if self.aw.qmc.mode == 'F':
                            probe1 = fromCtoFstrict(probe1)
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    try:
                        probe2 = self.phidget1048getSensorReading(mode*2 + 1,1)
                        if self.aw.qmc.mode == 'F':
                            probe2 = fromCtoFstrict(probe2)
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    return probe1, probe2
                if mode == 2:
                    try:
                        at = self.PhidgetTemperatureSensor[0].getTemperature()
                        if self.aw.qmc.mode == 'F':
                            at = fromCtoFstrict(at)
                        return at,-1
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                        return -1,-1
                return -1,-1
            if retry:
                libtime.sleep(0.1)
                return self.PHIDGET1048temperature(deviceType,mode,False)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            try:
                if self.PhidgetTemperatureSensor and self.PhidgetTemperatureSensor[0].getAttached():
                    self.PhidgetTemperatureSensor[0].close()
                if mode != 2 and self.PhidgetTemperatureSensor and len(self.PhidgetTemperatureSensor)>1 and self.PhidgetTemperatureSensor[1].getAttached():
                    self.PhidgetTemperatureSensor[1].close()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            self.Phidget1048values = [[],[],[],[]]
            self.Phidget1048lastvalues = [-1.0]*4
            self.PhidgetTemperatureSensor = None
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' PHIDGET1048temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1

#--- code for the Phidgets 1046

    # takes a bridge value in mV/V and returns the resistance of the corresponding RTD, assuming the RTD is connected
    # via a Wheatstone Bridge build from 1K ohm resistors
    # http://en.wikipedia.org/wiki/Wheatstone_bridge
    # Note: the 1046 returns the bridge value in mV/V
    @staticmethod
    def R_RTD_WS(bv:float) -> float:
        return (1000 * (1000 - 2 * bv))/(1000 + 2 * bv)

    # takes a bridge value in mV/V and returns the resistance of the corresponding RTD, assuming the RTD is connected
    # via a Voltage Divider build from 1K ohm resistors
    # http://en.wikipedia.org/wiki/Voltage_divider
    # Note: the 1046 returns the bridge value in mV/V
    @staticmethod
    def R_RTD_DIV(bv:float) -> float:
        return (2000 * bv) / (1000 - bv)

    # this formula results from a direct mathematical linearization of the Callendar-Van Dusen equation
    # see Analog Devices Application Note AN-709 http://www.analog.com/static/imported-files/application_notes/AN709_0.pdf
    # Wikipedia http://en.wikipedia.org/wiki/Resistance_thermometer
    #  or http://www.abmh.de
    @staticmethod
    def rRTD2PT100temp(R_RTD:float) -> float:
        Z1 = -3.9083e-03
        Z2 = 1.76e-05
        Z3 = -2.31e-08
        Z4 = -1.155e-06
        try:
            return (Z1 + math.sqrt(abs(Z2 + (Z3 * R_RTD))))/Z4
        except Exception: # pylint: disable=broad-except
            return -1

    # convert the BridgeValue given by the PhidgetBridge to a temperature value assuming a PT100 probe
    # see http://www.phidgets.com/docs/3175_User_Guide
    # this one is a simpler and less accurate approximation as above that directly gives the temperature for a given bridge value in mV/V,
    # that works only for the Voltage Divider case
#    def bridgeValue2PT100(self, bv:float) -> float:
#        bvf = bv / (1000 - bv)
#        return 4750.3 * bvf * bvf + 4615.6 * bvf - 242.615

    def phidget1046TemperatureChanged(self, v:float, channel:int) -> None:
        try:
            #### lock shared resources #####
            self.Phidget1046semaphores[channel].acquire(1)
            temp = self.bridgeValue2Temperature(channel,v*1000) # Note in Phidgets API v22 this factor 1000 has to be added
            if self.aw.qmc.mode == 'F' and self.aw.qmc.phidget1046_formula[channel] != 2:
                temp = fromCtoFstrict(temp)
            self.Phidget1046values[channel].append((temp,libtime.time()))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        finally:
            if self.Phidget1046semaphores[channel].available() < 1:
                self.Phidget1046semaphores[channel].release(1)

    def bridgeValue2Temperature(self, i:int, bv:float) -> float:
        v:float = -1.
        try:
            if self.aw.qmc.phidget1046_formula[i] == 0:
                v = self.rRTD2PT100temp(self.R_RTD_WS(abs(bv)))  # we add the abs() here to support inverted wirings
            elif self.aw.qmc.phidget1046_formula[i] == 1:
                v = self.rRTD2PT100temp(self.R_RTD_DIV(abs(bv)))  # we add the abs() here to support inverted wirings
            elif self.aw.qmc.phidget1046_formula[i] == 2:
                v = bv # no abs() for raw values
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message', 'Exception:') + ' bridgeValue2Temperature(): {0}').format(str(e)),getattr(exc_tb, 'tb_lineno', '?'))
        return v

    def phidget1046getTemperature(self, i:int, idx:int) -> float:
        v:float = -1.
        if self.PhidgetBridgeSensor is not None:
            try:
                bv:float = self.PhidgetBridgeSensor[idx].getVoltageRatio() * 1000 # Note in Phidgets API v22 this factor 1000 has to be added

# test values for the bridge value to temperature conversion
#            bv = 51.77844 # about room temperature for Voltage Divider wiring
#            bv = 400.2949 # about room temperature for Wheatstone Bridge

                v = self.bridgeValue2Temperature(i,bv)
                if self.aw.qmc.mode == 'F' and self.aw.qmc.phidget1046_formula[i] != 2:
                    v = fromCtoFstrict(v)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                v = -1
        return v

    def phidget1046getSensorReading(self, channel:int, idx:int) -> float:
        if self.aw.qmc.phidget1046_async[channel]:
            res:float|None = None
            try:
                #### lock shared resources #####
                self.Phidget1046semaphores[channel].acquire(1)
                now = libtime.time()
                start_of_interval = now-self.aw.qmc.delay/1000
                # 1. just consider async readings taken within the previous sampling interval
                # and associate them with the (arrival) time since the begin of that interval
                valid_readings = [(r,t - start_of_interval) for (r,t) in self.Phidget1046values[channel] if t > start_of_interval]
                if len(valid_readings) > 0:
                    # 2. calculate the value
                    # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                    readings = [r for (r, _) in valid_readings]
                    weights = [t for (_, t) in valid_readings]
                    import wquantiles
                    res = float(wquantiles.median(numpy.array(readings),numpy.array(weights))) # type:ignore[arg-type, unused-ignore] # pyright: ignore[reportArgumentType]
                    # 3. consume old readings
                    self.Phidget1046values[channel] = []

#                if len(self.Phidget1046values[channel]) > 0:
##                    res = numpy.average(self.Phidget1046values[channel])
#                    res = numpy.median(self.Phidget1046values[channel])
#                    self.Phidget1046values[channel] = self.Phidget1046values[channel][-round((self.aw.qmc.delay/self.aw.qmc.phidget1046_dataRate)):]
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                self.Phidget1046values[channel] = []
            finally:
                if self.Phidget1046semaphores[channel].available() < 1:
                    self.Phidget1046semaphores[channel].release(1)
            if res is None:
                if self.Phidget1046lastvalues[channel] == -1: # there is no last value yet, we take a sync value
                    res = self.phidget1046getTemperature(channel,idx)
                    self.Phidget1046lastvalues[channel] = res
                    return res
                return float(self.Phidget1046lastvalues[channel])
            self.Phidget1046lastvalues[channel] = res
            return res
        return self.phidget1046getTemperature(channel,idx)

    def configure1046(self, idx:int) -> None:
        if self.PhidgetBridgeSensor is not None and len(self.PhidgetBridgeSensor) > idx:
            channel:int = self.PhidgetBridgeSensor[idx].getChannel()
            if channel < 4:
                # set gain
                try:
                    self.PhidgetBridgeSensor[idx].setBridgeGain(PHIDGET_GAIN_VALUE(self.aw.qmc.phidget1046_gain[channel]))
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                # set rate
                try:
                    self.PhidgetBridgeSensor[idx].setDataInterval(self.aw.qmc.phidget1046_dataRate)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                # set voltage ratio change trigger to 0 (fire every DataInterval)
                try:
                    self.PhidgetBridgeSensor[idx].setVoltageRatioChangeTrigger(0)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                # enable channel
                try:
                    self.PhidgetBridgeSensor[idx].setBridgeEnabled(True)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                if self.aw.qmc.phidget1046_async[channel]:
                    self.PhidgetBridgeSensor[idx].setOnVoltageRatioChangeHandler(lambda _,v:self.phidget1046TemperatureChanged(v,channel)) # pyright:ignore[reportUnknownArgumentType]
                else:
                    self.PhidgetBridgeSensor[idx].setOnVoltageRatioChangeHandler(None)
                # reset async value
                self.Phidget1046values[channel] = []
                self.Phidget1046lastvalues[channel] = -1

    def phidget1046attached(self, serial:int, port:int|None, deviceType:int, idx:int) -> None:
        _log.debug('phidget1046attached(%s,%s,%s,%s)',serial,port,deviceType,idx)
        try:
            self.configure1046(idx)
            if self.PhidgetBridgeSensor is not None and self.aw.qmc.phidgetManager is not None:
                channel:int = self.PhidgetBridgeSensor[idx].getChannel()
                self.aw.qmc.phidgetManager.reserveSerialPort(serial,port,channel,'PhidgetVoltageRatioInput',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    if deviceType == DeviceID.PHIDID_1046:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget 1046 attached'))
                    else:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1500 attached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def phidget1046detached(self, serial:int, port:int|None, deviceType:int, idx:int) -> None:
        _log.debug('phidget1046detached(%s,%s,%s,%s)',serial,port,deviceType,idx)
        try:
            if self.PhidgetBridgeSensor is not None and self.aw.qmc.phidgetManager is not None:
                channel:int = self.PhidgetBridgeSensor[idx].getChannel()
                self.aw.qmc.phidgetManager.releaseSerialPort(serial,port,channel,'PhidgetVoltageRatioInput',deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    if deviceType == DeviceID.PHIDID_1046:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget 1046 detached'))
                    else:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1500 detached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    # mode = 0 for probe 1 and 2; mode = 1 for probe 3 and 4
    # device_type = 0 for Phidget 1046, device_type = 1 for Phidget DAQ1500
    def PHIDGET1046temperature(self, mode:int = 0, retry:bool = True, device_type:int = 0) -> tuple[float, float]:
        deviceType = DeviceID.PHIDID_1046
        if device_type == 1:
            deviceType = DeviceID.PHIDID_DAQ1500
        try:
            if not self.PhidgetBridgeSensor and self.aw.qmc.phidgetManager is not None:
                ser = None
                port = None
                if mode == 0:
                    # we scan for available main device
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageRatioInput',deviceType,0,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                # in all other cases, we check for existing serial/port pairs from attaching the main channels 1+2 of the device
                elif mode == 1:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageRatioInput',deviceType,2,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is not None:
                    self.PhidgetBridgeSensor = [VoltageRatioInput(),VoltageRatioInput()]

                    try:
                        for i in [0,1]:
                            if self.aw.qmc.phidgetRemoteFlag:
                                self.addPhidgetServer()
                            if port is not None:
                                self.PhidgetBridgeSensor[i].setHubPort(port)
                            self.PhidgetBridgeSensor[i].setDeviceSerialNumber(ser)
                            self.PhidgetBridgeSensor[i].setChannel(mode*2+i)
                            if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                                self.PhidgetBridgeSensor[i].setIsRemote(True)
                                self.PhidgetBridgeSensor[i].setIsLocal(False)
                            self.PhidgetBridgeSensor[i].setOnAttachHandler(lambda _,x=i:self.phidget1046attached(ser,port,deviceType,x)) # type:ignore[misc]
                            self.PhidgetBridgeSensor[i].setOnDetachHandler(lambda _,x=i:self.phidget1046detached(ser,port,deviceType,x)) # type:ignore[misc]
                            libtime.sleep(.1)
                            try:
                                if len(self.PhidgetBridgeSensor)>i:
                                    self.PhidgetBridgeSensor[i].open() #.openWaitForAttachment(timeout)
                            except Exception: # pylint: disable=broad-except
                                pass
                        # we need to give this device a bit time to attach, otherwise it will be considered for another Artisan channel of the same type
                        if self.aw.qmc.phidgetRemoteOnlyFlag:
                            libtime.sleep(.8)
                        else:
                            libtime.sleep(.5)
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                        #_, _, exc_tb = sys.exc_info()
                        #self.aw.qmc.adderror((QApplication.translate("Error Message","Exception:") + " PHIDGET1046temperature() {0}").format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
                        try:
                            if self.PhidgetBridgeSensor and self.PhidgetBridgeSensor[0].getAttached():
                                self.PhidgetBridgeSensor[0].close()
                            if self.PhidgetBridgeSensor and len(self.PhidgetBridgeSensor)>1 and self.PhidgetBridgeSensor[1].getAttached():
                                self.PhidgetBridgeSensor[1].close()
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.Phidget1046values = [[],[],[],[]]
                        self.Phidget1046lastvalues = [-1.0]*4
                        self.PhidgetBridgeSensor = None
            if self.PhidgetBridgeSensor and len(self.PhidgetBridgeSensor) == 2 and self.PhidgetBridgeSensor[0].getAttached() and self.PhidgetBridgeSensor[1].getAttached():
                if mode in {0, 1}:
                    probe1:float = -1.
                    probe2:float = -1.
                    try:
                        probe1 = self.phidget1046getSensorReading(mode*2,0)
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    try:
                        probe2 = self.phidget1046getSensorReading(mode*2+1,1)
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    return probe1, probe2
                return -1,-1
            if retry:
                libtime.sleep(0.1)
                return self.PHIDGET1046temperature(mode,False)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            try:
                if self.PhidgetBridgeSensor and self.PhidgetBridgeSensor[0].getAttached():
                    self.PhidgetBridgeSensor[0].close()
                if self.PhidgetBridgeSensor and len(self.PhidgetBridgeSensor)>1 and self.PhidgetBridgeSensor[1].getAttached():
                    self.PhidgetBridgeSensor[1].close()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            self.Phidget1046values = [[],[],[],[]]
            self.Phidget1046lastvalues = [-1.0]*4
            self.PhidgetBridgeSensor = None
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' PHIDGET1046temperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1

#-----------------------------

    # takes a string of the form "<serial>[:<hubport>]" or None and returns serial and hubport numbers
    @staticmethod
    def serialString2serialPort(serial:str|None) -> tuple[int|None, int|None]:
        if serial is None:
            return None, None
        serial_split = serial.split(':')
        s = None
        p = None
        try:
            s = int(serial_split[0])
        except Exception: # pylint: disable=broad-except
            pass
        try:
            p = int(serial_split[1])
        except Exception: # pylint: disable=broad-except
            pass
        return s,p

    # takes serial and hubport as integers and returns the composed serial string
    @staticmethod
    def serialPort2serialString(serial:int|None, port:int|None) -> str|None:
        if serial is None and port is None:
            return None
        if port is None:
            return str(serial)
        return str(serial) + ':' + str(port)

#-----------------------------

    def phidgetOUTattached(self, ch:'Phidget') -> None: # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('phidgetOUTattached(%s)',ch)
        if self.aw.qmc.phidgetManager is not None:
            self.aw.qmc.phidgetManager.reserveSerialPort(
                ch.getDeviceSerialNumber(), # serial
                ch.getHubPort(), # port
                ch.getChannel(), # channel
                ch.getChannelClassName(), # phidget_class_name
                ch.getDeviceID(), # device_id
                remote=self.aw.qmc.phidgetRemoteFlag,
                remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)

    def phidgetOUTdetached(self,ch:'Phidget') -> None: # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('phidgetOUTdetached(%s)',ch)
        if self.aw.qmc.phidgetManager is not None:
            self.aw.qmc.phidgetManager.releaseSerialPort(
                ch.getDeviceSerialNumber(), # serial
                ch.getHubPort(), # port
                ch.getChannel(), # channel
                ch.getChannelClassName(), # phidget_class_name
                ch.getDeviceID(), # device_id
                remote=self.aw.qmc.phidgetRemoteFlag,
                remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)

#--- Phidget IO Binary Output
#  only supporting (trying to attach in this order)
#      4 channel Phidget 1014, OUT1100, REL1000, REL1100, REL1101
#      8 channel Phidget 1017
#      8 channel Phidget 1010, 1013, 1018, 1019 modules
#  commands: set(n,0), set(n,1), toggle(n) with n channel number

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetBinaryOUTattach(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetBinaryOUTattach(%s,%s)',channel,serial)
        if serial not in self.aw.ser.PhidgetDigitalOut:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                ser:int|None = None
                s,p = self.serialString2serialPort(serial)
                for phidget_id in [DeviceID.PHIDID_1014,DeviceID.PHIDID_OUT1100,DeviceID.PHIDID_REL1000,DeviceID.PHIDID_REL1100]:
                    if ser is None:
                        ser,_ = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',phidget_id,channel,
                                remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                ports = 4
                if ser is None:
                    ser,_ = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',DeviceID.PHIDID_1017,
                                remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 8
                # try to attach up to 8 IO channels of the first Phidget 1010, 1013, 1018, 1019 module
                if ser is None:
                    ser,_ = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',DeviceID.PHIDID_1010_1013_1018_1019,
                                remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 8
                # try to attach up to 16 IO channels of the first Phidget REL1101 module
                if ser is None:
                    ser,_ = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',DeviceID.PHIDID_REL1101,
                                remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 16
                if ser is not None:
                    self.aw.ser.PhidgetDigitalOut[serial] = []
                    for i in range(ports):
                        do = DigitalOutput()
                        do.setChannel(i)
                        do.setDeviceSerialNumber(ser)
                        if self.aw.qmc.phidgetRemoteFlag:
                            do.setIsRemote(True)
                            do.setIsLocal(False)
                        elif not self.aw.qmc.phidgetRemoteFlag:
                            do.setIsRemote(False)
                            do.setIsLocal(True)
                        self.aw.ser.PhidgetDigitalOut[serial].append(do)
        try:
            ch = self.aw.ser.PhidgetDigitalOut[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1000)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort()) # NOTE: ch.getHubPort() returns -1 if not yet attached
                    if si is not None:
                        self.aw.ser.PhidgetDigitalOut[si] = self.aw.ser.PhidgetDigitalOut[None]
        except Exception: # pylint: disable=broad-except
            pass

    def phidgetBinaryOUTpulse(self, channel:int, millis:float, serial:str|None = None) -> None:
        self.phidgetBinaryOUTset(channel, True, serial)
#        QTimer.singleShot(int(round(millis)),lambda : self.phidgetBinaryOUTset(channel,0))
        # QTimer (which does not work being called from a QThread) call replaced by the next 2 lines (event actions are now started in an extra thread)
        # the following solution has the drawback to block the eventaction thread
#        libtime.sleep(millis/1000.)
#        self.phidgetBinaryOUTset(channel,0)
        # so we use a QTimer.singleShot running in the main thread
        if serial is None:
            self.aw.singleShotPhidgetsPulseOFF.emit(channel,millis,'BinaryOUTset')
        else:
            self.aw.singleShotPhidgetsPulseOFFSerial.emit(channel,millis,'BinaryOUTset',serial)

    # value: True or False
    def phidgetBinaryOUTset(self, channel:int, value:bool, serial:str|None = None) -> bool:
        _log.debug('phidgetBinaryOUTset(%s,%s,%s)',channel,value,serial)
        res = False
        self.phidgetBinaryOUTattach(channel,serial)
        if serial in self.aw.ser.PhidgetDigitalOut:
            # set state of the given channel
            out = self.aw.ser.PhidgetDigitalOut[serial]
            try:
                if len(out) > channel and out[channel].getAttached():
                    cast(DigitalOutput, out[channel]).setState(value)
                    res = True
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                res = False
        return res

    # returns: True or False (default)
    def phidgetBinaryOUTget(self, channel:int, serial:str|None = None) -> bool:
        _log.debug('phidgetBinaryOUTget(%s,%s)',channel,serial)
        self.phidgetBinaryOUTattach(channel,serial)
        res = False
        if serial in self.aw.ser.PhidgetDigitalOut:
            # get state of the given channel
            out = self.aw.ser.PhidgetDigitalOut[serial]
            try:
                if len(out) > channel and out[channel].getAttached():
                    res = cast(DigitalOutput, out[channel]).getState()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
        _log.debug(' => phidgetBinaryOUTget: %s',res)
        return res

    def phidgetBinaryOUTtoggle(self, channel:int, serial:str|None = None) -> bool:
        _log.debug('phidgetBinaryOUTtoggle(%s,%s)',channel,serial)
        return self.phidgetBinaryOUTset(channel,not self.phidgetBinaryOUTget(channel,serial),serial)

    def phidgetBinaryOUTclose(self) -> None:
        _log.debug('phidgetBinaryOUTclose')
        for o in self.aw.ser.PhidgetDigitalOut:
            out = self.aw.ser.PhidgetDigitalOut[o]
            for i, _ in enumerate(out):
                try:
                    if out[i].getAttached():
                        self.phidgetOUTdetached(out[i])
                    out[i].close()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
        self.aw.ser.PhidgetDigitalOut = {}


#--- Phidget Digital PWM Output
#  only supporting
#           4 channel Phidget OUT1100, REL1100
#          16 channel Phidget REL1101
#  commands: out(n,v) and toggle(n) with n channel number and value v from [0-100]
#    toggle switches between last value != 0 and 0

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetOUTattach(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetOUTattach(%s,%s)',channel,serial)
        if serial not in self.aw.ser.PhidgetDigitalOut:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                # try to attach the 4 channels of the Phidget OUT1100 module
                ser:int|None = None
                s,p = self.serialString2serialPort(serial)
                port = None
                for phidget_id in [DeviceID.PHIDID_OUT1100,DeviceID.PHIDID_REL1100]:
                    if ser is None:
                        ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',phidget_id,channel,
                                remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    else:
                        break
                ports = 4
                if ser is None:
                    ports = 16
                    for phidget_id in [DeviceID.PHIDID_REL1101]:
                        if ser is None:
                            ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',phidget_id,channel,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                        else:
                            break
                if ser is not None:
                    self.aw.ser.PhidgetDigitalOut[serial] = []
                    self.aw.ser.PhidgetDigitalOutLastPWM[serial] = [0.0]*ports # 0-100
                    self.aw.ser.PhidgetDigitalOutLastToggle[serial] = [None]*ports
                    for i in range(ports):
                        do = DigitalOutput()
                        if port is not None:
                            do.setHubPort(port)
                        do.setChannel(i)
                        do.setDeviceSerialNumber(ser)
                        if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                            do.setIsRemote(True)
                            do.setIsLocal(False)
                        elif not self.aw.qmc.phidgetRemoteFlag:
                            do.setIsRemote(False)
                            do.setIsLocal(True)
                        self.aw.ser.PhidgetDigitalOut[serial].append(do)

        try:
            ch = self.aw.ser.PhidgetDigitalOut[serial][channel]
            if not ch.getAttached():
                ch.setOnAttachHandler(self.phidgetOUTattached)
                ch.setOnDetachHandler(self.phidgetOUTdetached)
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1200)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort())
                    if si is not None:
                        self.aw.ser.PhidgetDigitalOut[si] = self.aw.ser.PhidgetDigitalOut[None]
                        self.aw.ser.PhidgetDigitalOutLastPWM[si] = self.aw.ser.PhidgetDigitalOutLastPWM[None]
                        self.aw.ser.PhidgetDigitalOutLastToggle[si] = self.aw.ser.PhidgetDigitalOutLastToggle[None]
        except Exception: # pylint: disable=broad-except
            pass

    def phidgetOUTtogglePWM(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetOUTtogglePWM(%s,%s)',channel,serial)
        self.phidgetOUTattach(channel,serial) # this is to ensure that the lastToggle/lastPWM structures are allocated
        if serial in self.aw.ser.PhidgetDigitalOut:
            lastPWM = self.aw.ser.PhidgetDigitalOutLastPWM[serial][channel]
            lastToggle = self.aw.ser.PhidgetDigitalOutLastToggle[serial][channel]
            if lastPWM == 0:
                # we switch on
                if lastToggle is None:
                    self.phidgetOUTsetPWM(channel,100,serial)
                else:
                    # we have a lastPWM from before toggling off
                    self.phidgetOUTsetPWM(channel,lastToggle,serial)
            else:
                # we switch off
                self.phidgetOUTsetPWM(channel,0,serial)
                self.aw.ser.PhidgetDigitalOutLastToggle[serial][channel] = lastPWM # remember lastPWM to be able to switch on again
                if serial is None:
                    # also establish for the entry with serial number
                    s = self.aw.ser.PhidgetDigitalOut[serial][channel].getDeviceSerialNumber()
                    ser = self.serialPort2serialString(s,self.aw.ser.PhidgetDigitalOut[serial][channel].getHubPort())
                    try:
                        self.aw.ser.PhidgetDigitalOutLastToggle[ser][channel] = lastPWM # remember lastPWM to be able to switch on again
                    except Exception:  # pylint: disable=broad-except
                        pass
                    try:
                        self.aw.ser.PhidgetDigitalOutLastToggle[str(s)][channel] = lastPWM # remember lastPWM to be able to switch on again
                    except Exception:  # pylint: disable=broad-except
                        pass

    def phidgetOUTpulsePWM(self, channel:int, millis:float, serial:str|None = None) -> None:
        _log.debug('phidgetOUTpulsePWM(%s,%s,%s)',channel,millis,serial)
        self.phidgetOUTsetPWM(channel,100,serial)
        if serial is None:
            self.aw.singleShotPhidgetsPulseOFF.emit(channel,millis,'OUTsetPWM')
        else:
            self.aw.singleShotPhidgetsPulseOFFSerial.emit(channel,millis,'OUTsetPWM',serial)

    # value: 0-100
    def phidgetOUTsetPWM(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetOUTsetPWM(%s,%s,%s)',channel,value,serial)
        self.phidgetOUTattach(channel,serial)
        if serial in self.aw.ser.PhidgetDigitalOut:
            out = self.aw.ser.PhidgetDigitalOut[serial]
            # set PWM of the given channel
            try:
                if len(out) > channel and out[channel].getAttached():
                    cast(DigitalOutput, out[channel]).setDutyCycle(value/100.)
                    self.aw.ser.PhidgetDigitalOutLastPWM[serial][channel] = value
                    self.aw.ser.PhidgetDigitalOutLastToggle[serial][channel] = None # clears the lastToggle value
                    if serial is None:
                        # also establish for the entry with serial number
                        s = out[channel].getDeviceSerialNumber()
                        sr = self.serialPort2serialString(s, out[channel].getHubPort())
                        try:
                            self.aw.ser.PhidgetDigitalOutLastPWM[sr][channel] = value
                            self.aw.ser.PhidgetDigitalOutLastToggle[sr][channel] = None # clears the lastToggle value
                        except Exception: # pylint: disable=broad-except
                            pass
                        try:
                            self.aw.ser.PhidgetDigitalOutLastPWM[str(s)][channel] = value
                            self.aw.ser.PhidgetDigitalOutLastToggle[str(s)][channel] = None # clears the lastToggle value
                        except Exception: # pylint: disable=broad-except
                            pass
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    # value: real
    def phidgetOUTsetPWMfrequency(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetOUTsetPWMfrequency(%s,%s,%s)',channel,value,serial)
        self.phidgetOUTattach(channel,serial)
        if serial in self.aw.ser.PhidgetDigitalOut:
            out = self.aw.ser.PhidgetDigitalOut[serial]
            # set PWM frequency for all channels of the module
            try:
                v = max(100.0, min(20000.0, value))
                if len(out) > channel and out[channel].getAttached():
                    cast(DigitalOutput, out[channel]).setFrequency(v)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def phidgetOUTclose(self) -> None:
        _log.debug('phidgetOUTclose()')
        for m in self.aw.ser.PhidgetDigitalOut:
            out = self.aw.ser.PhidgetDigitalOut[m]
            for i, _ in enumerate(out):
                try:
                    if out[i].getAttached():
                        self.phidgetOUTdetached(out[i])
                    out[i].close()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
        self.aw.ser.PhidgetDigitalOut = {}
        self.aw.ser.PhidgetDigitalOutLastPWM = {}
        self.aw.ser.PhidgetDigitalOutLastToggle = {}


#--- Phidget Digital PWMhub Output
#  only supporting 6 channel Phidget HUB module

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetOUTattachHub(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetOUTattachHub(%s,%s)',channel,serial)
        if serial not in self.aw.ser.PhidgetDigitalOutHub:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                # try to attach the 6 channels of the Phidget HUB module
                s,p = self.serialString2serialPort(serial)
                ser,_ = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDigitalOutput',DeviceID.PHIDID_DIGITALOUTPUT_PORT,channel,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                if ser is not None:
                    self.aw.ser.PhidgetDigitalOutHub[serial] = [DigitalOutput(),DigitalOutput(),DigitalOutput(),DigitalOutput(),DigitalOutput(),DigitalOutput()]
                    self.aw.ser.PhidgetDigitalOutLastPWMhub[serial] = [0.0]*6 # 0-100
                    self.aw.ser.PhidgetDigitalOutLastToggleHub[serial] = [None]*6
                    for i in range(6):
                        self.aw.ser.PhidgetDigitalOutHub[serial][i].setChannel(0)
                        self.aw.ser.PhidgetDigitalOutHub[serial][i].setHubPort(i)
                        self.aw.ser.PhidgetDigitalOutHub[serial][i].setDeviceSerialNumber(ser)
                        self.aw.ser.PhidgetDigitalOutHub[serial][i].setIsHubPortDevice(True)
                        if self.aw.qmc.phidgetRemoteFlag and self.aw.qmc.phidgetRemoteOnlyFlag:
                            self.aw.ser.PhidgetDigitalOutHub[serial][i].setIsRemote(True)
                            self.aw.ser.PhidgetDigitalOutHub[serial][i].setIsLocal(False)
                    if serial is None:
                        # we make this also accessible via its serial number
                        self.aw.ser.PhidgetDigitalOutHub[str(ser)] = self.aw.ser.PhidgetDigitalOutHub[None]
                        self.aw.ser.PhidgetDigitalOutLastPWMhub[str(ser)] = self.aw.ser.PhidgetDigitalOutLastPWMhub[None]
                        self.aw.ser.PhidgetDigitalOutLastToggleHub[str(ser)] = self.aw.ser.PhidgetDigitalOutLastToggleHub[None]
        try:
            ch = self.aw.ser.PhidgetDigitalOutHub[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1000)
        except Exception: # pylint: disable=broad-except
            pass

    def phidgetOUTtogglePWMhub(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetOUTtogglePWMhub(%s,%s)',channel,serial)
        self.phidgetOUTattachHub(channel,serial) # this is to ensure that the lastToggle/lastPWM structures are allocated
        if serial in self.aw.ser.PhidgetDigitalOutHub:
            lastToggle = self.aw.ser.PhidgetDigitalOutLastToggleHub[serial][channel]
            lastPWM = self.aw.ser.PhidgetDigitalOutLastPWMhub[serial][channel]
            if lastPWM == 0:
                # we switch on
                if lastToggle is None:
                    self.phidgetOUTsetPWMhub(channel,100,serial)
                else:
                    # we have a lastPWM from before toggling off
                    self.phidgetOUTsetPWMhub(channel,lastToggle,serial)
            else:
                # we switch off
                self.phidgetOUTsetPWMhub(channel,0,serial)
                self.aw.ser.PhidgetDigitalOutLastToggleHub[serial][channel] = lastPWM # remember lastPWM to be able to switch on again
                if serial is None:
                    # also establish for the entry with serial number
                    ser:str = str(self.aw.ser.PhidgetDigitalOutHub[serial][channel].getDeviceSerialNumber())
                    self.aw.ser.PhidgetDigitalOutLastToggleHub[ser][channel] = lastPWM # remember lastPWM to be able to switch on again


    def phidgetOUTpulsePWMhub(self, channel:int, millis:float, serial:str|None = None) -> None:
        _log.debug('phidgetOUTpulsePWMhub(%s,%s,%s)',channel,millis,serial)
        self.phidgetOUTsetPWMhub(channel,100,serial)
#        QTimer.singleShot(int(round(millis)),lambda : self.phidgetOUTsetPWMhub(channel,0))
        # QTimer (which does not work being called from a QThread) call replaced by the next 2 lines (event actions are now started in an extra thread)
        # the following solution has the drawback to block the eventaction thread
#        libtime.sleep(millis/1000.)
#        self.phidgetOUTsetPWMhub(channel,0)
        if serial is None:
            self.aw.singleShotPhidgetsPulseOFF.emit(channel,millis,'OUTsetPWMhub')
        else:
            self.aw.singleShotPhidgetsPulseOFFSerial.emit(channel,millis,'OUTsetPWMhub',serial)

    # channel: 0-5
    # value: 0-100
    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetOUTsetPWMhub(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetOUTsetPWMhub(%s,%s,%s)',channel,value,serial)
        self.phidgetOUTattachHub(channel,serial)
        if serial in self.aw.ser.PhidgetDigitalOutHub:
            outHub = self.aw.ser.PhidgetDigitalOutHub[serial]
            # set PWM of the given channel
            try:
                if len(outHub) > channel and outHub[channel].getAttached():
                    cast(DigitalOutput, outHub[channel]).setDutyCycle(value/100.)
                    self.aw.ser.PhidgetDigitalOutLastPWMhub[serial][channel] = value
                    self.aw.ser.PhidgetDigitalOutLastToggleHub[serial][channel] = None # clears the lastToggle value
                    if serial is None:
                        # also establish for the entry with serial number
                        sr:str = str(outHub[channel].getDeviceSerialNumber())
                        self.aw.ser.PhidgetDigitalOutLastPWMhub[sr][channel] = value
                        self.aw.ser.PhidgetDigitalOutLastToggleHub[sr][channel] = None # clears the lastToggle value
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def phidgetOUTcloseHub(self) -> None:
        _log.debug('phidgetOUTcloseHub')
        for h in self.aw.ser.PhidgetDigitalOutHub:
            outHub = self.aw.ser.PhidgetDigitalOutHub[h]
            for i, _ in enumerate(outHub):
                try:
                    if outHub[i].getAttached():
                        self.phidgetOUTdetached(outHub[i])
                    outHub[i].close()
                except Exception: # pylint: disable=broad-except
                    pass
        self.aw.ser.PhidgetDigitalOutHub = {}
        self.aw.ser.PhidgetDigitalOutLastPWMhub = {}
        self.aw.ser.PhidgetDigitalOutLastToggleHub = {}


#--- Phidget Analog Voltage Output
#  only supporting
#     1 channel Phidget OUT1000, OUT1001 and OUT1002
#     4 channel USB Phidget 1002
#  commands:
#    out(n,v[,serial]) with n channel number and value v voltage in V as a float, and serial the optional serial/port number of the addressed module
#    range(n,r[,serial]) with n channel number and value r either 5 or 10 for voltage range 0-5V or -10 to 10V voltage range, and serial the optional serial/port number of the addressed module

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetVOUTattach(self, channel:int, serial:str|None) -> None:
        _log.debug('phidgetVOUTattach(%s,%s)',channel,serial)
        s = None
        p = None
        if serial not in self.aw.ser.PhidgetAnalogOut:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                # try to attach the Phidget OUT100x module
                s,p = self.serialString2serialPort(serial)
                ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageOutput',DeviceID.PHIDID_OUT1000,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                ports = 1
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageOutput',DeviceID.PHIDID_OUT1001,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageOutput',DeviceID.PHIDID_OUT1002,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetVoltageOutput',DeviceID.PHIDID_1002,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 4
                if ser is not None:
                    self.aw.ser.PhidgetAnalogOut[serial] = []
                    for i in range(ports):
                        vo = VoltageOutput()
                        if port is not None:
                            vo.setHubPort(port)
                        vo.setDeviceSerialNumber(ser)
                        vo.setChannel(i)
                        if self.aw.qmc.phidgetRemoteOnlyFlag and self.aw.qmc.phidgetRemoteFlag:
                            vo.setIsRemote(True)
                            vo.setIsLocal(False)
                        elif not self.aw.qmc.phidgetRemoteFlag:
                            vo.setIsRemote(False)
                            vo.setIsLocal(True)
                        self.aw.ser.PhidgetAnalogOut[serial].append(vo)
        try:
            ch = self.aw.ser.PhidgetAnalogOut[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1200)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort())
                    if si is not None:
                        self.aw.ser.PhidgetAnalogOut[si] = self.aw.ser.PhidgetAnalogOut[None]
            try:
                cast(VoltageOutput, self.aw.ser.PhidgetAnalogOut[str(s)][channel]).setEnabled(True) # the output on this device is always enabled
            except Exception: # pylint: disable=broad-except
                pass # the OUT1001/OUT1002 do not offer this API and are always enabled
        except Exception: # pylint: disable=broad-except
            pass

    # value: float
    # returns True or False indicating set status
    def phidgetVOUTsetVOUT(self, channel:int, value:float, serial:str|None = None) -> bool:
        _log.debug('phidgetVOUTsetVOUT(%s,%s,%s)',channel,value,serial)
        res = False
        self.phidgetVOUTattach(channel,serial)
        if serial in self.aw.ser.PhidgetAnalogOut:
            out = self.aw.ser.PhidgetAnalogOut[serial]
            # set voltage output
            try:
                if len(out) > channel and out[channel].getAttached():
                    cast(VoltageOutput, out[channel]).setVoltage(value)
                    res = True
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                res = False
        return res

    # value: int (either 5 or 10)
    # returns True or False indicating set status
    def phidgetVOUTsetRange(self, channel:int, value:int, serial:str|None = None) -> bool:
        _log.debug('phidgetVOUTsetRange(%s,%s,%s)',channel,value,serial)
        res = False
        self.phidgetVOUTattach(channel,serial)
        if serial in self.aw.ser.PhidgetAnalogOut:
            out = self.aw.ser.PhidgetAnalogOut[serial]
            # set voltage output
            try:
                if len(out) > channel and out[channel].getAttached():
                    out_channel:VoltageOutput = cast(VoltageOutput, out[channel])
                    if value == 5:
                        out_channel.setVoltageOutputRange(VoltageOutputRange.VOLTAGE_OUTPUT_RANGE_5V)
                    else:
                        out_channel.setVoltageOutputRange(VoltageOutputRange.VOLTAGE_OUTPUT_RANGE_10V)
                    res = True
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
                res = False
        return res

    def phidgetVOUTclose(self) -> None:
        _log.debug('phidgetVOUTclose')
        for c in self.aw.ser.PhidgetAnalogOut:
            out = self.aw.ser.PhidgetAnalogOut[c]
            for i, _ in enumerate(out):
                try:
                    if out[i].getAttached():
                        try:
                            cast(VoltageOutput, out[i]).setEnabled(False) # the output on this device is always enabled
                        except Exception: # pylint: disable=broad-except
                            pass # the OUT1001/OUT1002 do not offer this API and are always enabled
                        self.phidgetOUTdetached(out[i])
                    out[i].close()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
        self.aw.ser.PhidgetAnalogOut = {}


#--- Phidget DCMotor
#  only supporting
#     1 channel VINT DCC1000 and DCC1002
#     2 channel VINT DCC1003
#     1 channel VINT DCC1020
#     1 channel VINT DCC1100 (brushless DC motor controller)
#     1 channel VINT DCC1120 (brushless DC motor controller)
#  commands:
#     accel(c,v[,sn]) with c channel number and v acceleration as a float, and sn serial the optional serial/port number of the addressed module
#     vel(c,v[,sn])   with c channel number and v target velocity as a float, and sn serial the optional serial/port number of the addressed module

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetDCMotorAttach(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetDCMotorAttach(%s,%s)', channel, serial)
        if serial not in self.aw.ser.PhidgetDCMotor:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                # try to attach the DCMotor modules
                s,p = self.serialString2serialPort(serial)
                ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDCMotor',DeviceID.PHIDID_DCC1000,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                ports:int = 1
                brushless:bool = False
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDCMotor',DeviceID.PHIDID_DCC1002,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDCMotor',DeviceID.PHIDID_DCC1003,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 2
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetDCMotor',DeviceID.PHIDID_DCC1020,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetBLDCMotor',DeviceID.PHIDID_DCC1100,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                    brushless = True
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetBLDCMotor',DeviceID.PHIDID_DCC1120,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                    brushless = True
                if ser is not None:
                    self.aw.ser.PhidgetDCMotor[serial] = []
                    for i in range(ports):
                        dcm:BLDCMotor|DCMotor = (BLDCMotor() if brushless else DCMotor())
                        if port is not None:
                            dcm.setHubPort(port)
                        dcm.setDeviceSerialNumber(ser)
                        dcm.setChannel(i)
                        if self.aw.qmc.phidgetRemoteOnlyFlag and self.aw.qmc.phidgetRemoteFlag:
                            dcm.setIsRemote(True)
                            dcm.setIsLocal(False)
                        elif not self.aw.qmc.phidgetRemoteFlag:
                            dcm.setIsRemote(False)
                            dcm.setIsLocal(True)
                        self.aw.ser.PhidgetDCMotor[serial].append(dcm)
        try:
            ch = self.aw.ser.PhidgetDCMotor[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1200)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort())
                    if si is not None:
                        self.aw.ser.PhidgetDCMotor[si] = self.aw.ser.PhidgetDCMotor[None]
        except Exception: # pylint: disable=broad-except
            pass

    # value: float
    def phidgetDCMotorSetAcceleration(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetDCMotorSetAcceleration(%s,%s,%s)',channel,value,serial)
        self.phidgetDCMotorAttach(channel,serial)
        if serial in self.aw.ser.PhidgetDCMotor:
            dcm = self.aw.ser.PhidgetDCMotor[serial]
            # set velocity
            try:
                if len(dcm) > channel and dcm[channel].getAttached():
                    cast(DCMotor, dcm[channel]).setAcceleration(value)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    # value: float
    def phidgetDCMotorSetVelocity(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetDCMotorSetVelocity(%s,%s,%s)',channel,value,serial)
        self.phidgetDCMotorAttach(channel,serial)
        if serial in self.aw.ser.PhidgetDCMotor:
            dcm = self.aw.ser.PhidgetDCMotor[serial]
#            self.aw.sendmessage('dcm found')
            # set velocity
            try:
                if len(dcm) > channel and dcm[channel].getAttached():
                    cast(DCMotor, dcm[channel]).setTargetVelocity(value)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    # value: float
    def phidgetDCMotorSetCurrentLimit(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetDCMotorSetCurrentLimit(%s,%s,%s)',channel,value,serial)
        self.phidgetDCMotorAttach(channel,serial)
        if serial in self.aw.ser.PhidgetDCMotor:
            dcm = self.aw.ser.PhidgetDCMotor[serial]
            # set current limit
            try:
                if len(dcm) > channel and dcm[channel].getAttached():
                    cast(DCMotor, dcm[channel]).setCurrentLimit(value)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def phidgetDCMotorClose(self) -> None:
        _log.debug('phidgetDCMotorClose')
        for c in self.aw.ser.PhidgetDCMotor:
            dcm = self.aw.ser.PhidgetDCMotor[c]
            for i, _ in enumerate(dcm):
                try:
                    if dcm[i].getAttached():
                        self.phidgetOUTdetached(dcm[i])
                    dcm[i].close()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
        self.aw.ser.PhidgetDCMotor = {}




#--- Yoctopuce Voltage Output
#  only supporting
#     2 channel Yocto-0-10V-Tx
#  commands: vout(c,v[,sn]) with c the channel (1 or 2), v voltage in V as a float [0.0-10.0], and sn the modules serial number or its logical name

    # module_id is a string that is either None, a module serial number or a module logical name
    # it is assumed that the modules two channels do not have custom function names different from
    # voltageOutput1 and voltageOutput2
    def yoctoVOUTattach(self, c:int, module_id:str|None) -> 'YVoltageOutput|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoVOUTattach(%s,%s)',c,module_id)
        # check if VoltageOutput object for channel c and module_id is already attached
        voltageOutputs = self.aw.ser.YOCTOvoltageOutputs
        m = next((x for x in voltageOutputs if
                x.get_functionId() == 'voltageOutput'+str(c) and
                (module_id is None or module_id == x.get_serialNumber() or module_id == x.get_logicalName())),
                None)
        if m is not None:
            return m
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_voltageoutput import YVoltageOutput
        if module_id is None:
            vout = YVoltageOutput.FirstVoltageOutput()
            if vout is None:
                return None
            m = vout.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOvoltageOutput = YVoltageOutput.FindVoltageOutput(target + '.voltageOutput' + str(c))
        if theYOCTOvoltageOutput.isOnline():
            self.aw.ser.YOCTOvoltageOutputs.append(theYOCTOvoltageOutput) # pyright:ignore[reportUnknownArgumentType]
            return theYOCTOvoltageOutput
        return None

    def yoctoVOUTsetVOUT(self, c:int, v:float, module_id:str|None = None) -> None:
        _log.debug('yoctoVOUTsetVOUT(%s,%s,%s)',c,v,module_id)
        try:
            m = self.yoctoVOUTattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_currentVoltage(v) # with v a voltage in V [0.0-10.0]
        except Exception: # pylint: disable=broad-except
            pass

    def yoctoVOUTclose(self) -> None:
        self.aw.ser.YOCTOvoltageOutputs = []
        try:
            YAPI.FreeAPI()
        except Exception: # pylint: disable=broad-except
            pass


#--- Yoctopuce Current Output
#  only supporting
#     1 channel Yocto-4-20mA-Tx
#  commands: cout(c[,sn]) with c current in mA as a float [3.0-21.0], and sn the modules serial number or its logical name

    # module_id is a string that is either None, a module serial number or a module logical name
    # it is assumed that the modules two channels do not have custom function names different from
    # voltageOutput1 and voltageOutput2
    def yoctoCOUTattach(self, module_id:str|None) -> 'YCurrentLoopOutput|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoCOUTattach(%s)',module_id)
        # check if YOCTOcurrentOutput object for module_id is already attached
        currentOutputs = self.aw.ser.YOCTOcurrentOutputs
        m = next((x for x in currentOutputs if
                x.get_functionId() == 'currentLoopOutput' and
                (module_id is None or module_id == x.get_serialNumber() or module_id == x.get_logicalName())),
                None)
        if m is not None:
            return m
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_currentloopoutput import YCurrentLoopOutput
        if module_id is None:
            cout = YCurrentLoopOutput.FirstCurrentLoopOutput()
            if cout is None:
                return None
            m = cout.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOcurrentOutput = YCurrentLoopOutput.FindCurrentLoopOutput(target + '.currentLoopOutput')
        if theYOCTOcurrentOutput.isOnline():
            self.aw.ser.YOCTOcurrentOutputs.append(theYOCTOcurrentOutput) # pyright:ignore[reportUnknownArgumentType]
            return theYOCTOcurrentOutput
        return None

    def yoctoCOUTsetCOUT(self, c:float, module_id:str|None = None) -> None:
        _log.debug('yoctoCOUTsetCOUT(%s,%s)',c,module_id)
        try:
            m = self.yoctoCOUTattach(module_id)
            if m is not None and m.isOnline():
                m.set_current(c) # with c a current in mA [3.0-21.0]
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoCOUTclose(self) -> None:
        _log.debug('yoctoCOUTclose')
        self.aw.ser.YOCTOcurrentOutputs = []
        try:
            YAPI.FreeAPI()
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)


#--- Yoctopuce PWM Output
#  only supporting
#     2 channel Yocto-PWM-Tx
#  commands:
#     enabled(c,b[,sn])
#     freq(c,f[,sn])
#     duty(c,d[,sn])
#     move(c,d,t[,sn])
#    with
#     c the channel (1 or 2)
#     b a bool given as 0, 1, False or True
#     f the frequency in Hz as an integer [0-1000000]
#     d the duty cycle in % as a float [0.0-100.0]
#     t the time as an integer in milliseconds
#     sn the modules serial number or its logical name

    # module_id is a string that is either None, a module serial number or a module logical name
    # it is assumed that the modules two channels do not have custom function names different from
    # pwmOutput1 and pwmOutput2
    def yoctoPWMattach(self, c:int, module_id:str|None) -> 'YPwmOutput|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoPWMattach(%s,%s)',c,module_id)
        # check if YPwmOutput object for channel c and module_id is already attached
        pwmOutputs = self.aw.ser.YOCTOpwmOutputs
        m = next((x for x in pwmOutputs if
                x.get_functionId() == 'pwmOutput'+str(c) and
                (module_id is None or module_id == x.get_serialNumber() or module_id == x.get_logicalName())),
                None)
        if m is not None:
            return m
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_pwmoutput import YPwmOutput
        if module_id is None:
            vout = YPwmOutput.FirstPwmOutput()
            if vout is None:
                return None
            m = vout.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOpwmOutput = YPwmOutput.FindPwmOutput(target + '.pwmOutput' + str(c))
        if theYOCTOpwmOutput.isOnline():
            self.aw.ser.YOCTOpwmOutputs.append(theYOCTOpwmOutput) # pyright:ignore[reportUnknownArgumentType]
            return theYOCTOpwmOutput
        return None

    def yoctoPWMenabled(self, c:int, b:bool, module_id:str|None = None) -> None:
        _log.debug('yoctoPWMenabled(%s,%s,%s)',c,b,module_id)
        try:
            m = self.yoctoPWMattach(c,module_id)
            if m is not None and m.isOnline():
                from yoctopuce.yocto_pwmoutput import YPwmOutput
                if b:
                    m.set_enabled(YPwmOutput.ENABLED_TRUE)
                else:
                    m.set_enabled(YPwmOutput.ENABLED_FALSE)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoPWMsetFrequency(self, c:int, f:float, module_id:str|None = None) -> None:
        _log.debug('yoctoPWMsetFrequency(%s,%s,%s)',c,f,module_id)
        try:
            m = self.yoctoPWMattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_frequency(f) # with f the frequency in Hz as an integer [0-1000000]
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoPWMsetDuty(self, c:int, d:float, module_id:str|None = None) -> None:
        _log.debug('yoctoPWMsetDuty(%s,%s,%s)',c,d,module_id)
        try:
            m = self.yoctoPWMattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_dutyCycle(d) # d the duty cycle in % as a float [0.0-100.0]
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoPWMmove(self, c:int, d:float, t:int, module_id:str|None = None) -> None:
        _log.debug('yoctoPWMmove(%s,%s,%s,%s)',c,d,t,module_id)
        try:
            m = self.yoctoPWMattach(c,module_id)
            if m is not None and m.isOnline():
                m.dutyCycleMove(d,t) # d the duty cycle in % as a float [0.0-100.0] and t the time as an integer in milliseconds
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoPWMclose(self) -> None:
        _log.debug('yoctoPWMclose')
        self.aw.ser.YOCTOpwmOutputs = []
        try:
            YAPI.FreeAPI()
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)


#--- Yoctopuce Relay Output
#  supporting
#     2 channel Yocto-Relay
#     1 channel Yocto-LatchedRelay
#     8 channel Yocto-MaxiCoupler-V2
#     1 channel Yocto-PowerRelay-V2
#     1 channel Yocto-PowerRelay-V3
#     5 channel Yocto-MaxiPowerRelay
#  commands:
#      on(c[,sn])
#      off(c[,sn])
#      flip(c[,sn])
#      pulse(c,delay,duration[,sn])
#    with c the channel, delay and duration in milliseconds, sn the option module serial number or its logical name as string

    # module_id is a string that is either None, a module serial number or a module logical name
    # it is assumed that the modules two channels do not have custom function names different from
    # relay1, relay2,...
    def yoctoRELattach(self, c:int, module_id:str|None) -> 'YRelay|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoRELattach(%s,%s)',c,module_id)
        # check if Relay object for channel c and module_id is already attached
        relays = self.aw.ser.YOCTOrelays
        m = next((x for x in relays if
                x.get_functionId() == 'relay'+str(c) and
                (module_id is None or module_id == x.get_serialNumber() or module_id == x.get_logicalName())),
                None)
        if m is not None:
            return m
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_relay import YRelay
        if module_id is None:
            rel = YRelay.FirstRelay()
            if rel is None:
                return None
            m = rel.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOrelay = YRelay.FindRelay(target + '.relay' + str(c))
        module = theYOCTOrelay.get_module()
        module.isOnline()
        if theYOCTOrelay.isOnline():
            self.aw.ser.YOCTOrelays.append(theYOCTOrelay) # pyright:ignore[reportUnknownArgumentType]
            return theYOCTOrelay
        return None

    def yoctoRELon(self, c:int, module_id:str|None = None) -> None:
        _log.debug('yoctoRELon(%s,%s)',c,module_id)
        try:
            m = self.yoctoRELattach(c,module_id)
            if m is not None and m.isOnline():
                from yoctopuce.yocto_relay import YRelay
                m.set_state(YRelay.STATE_B)
                #m.set_output(YRelay.OUTPUT_ON)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoRELoff(self, c:int, module_id:str|None = None) -> None:
        _log.debug('yoctoRELoff(%s,%s)',c,module_id)
        try:
            m = self.yoctoRELattach(c,module_id)
            if m is not None and m.isOnline():
                from yoctopuce.yocto_relay import YRelay
                m.set_state(YRelay.STATE_A)
                #m.set_output(YRelay.OUTPUT_OFF)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoRELflip(self, c:int, module_id:str|None = None) -> None:
        _log.debug('yoctoRELflip(%s,%s)',c,module_id)
        try:
            m = self.yoctoRELattach(c,module_id)
            if m is not None and m.isOnline():
                m.toggle()
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoRELpulse(self, c:int, delay:int, duration:int, module_id:str|None = None) -> None:
        _log.debug('yoctoRELpulse(%s,%s,%s,%s)',c,delay,duration,module_id)
        try:
            m = self.yoctoRELattach(c,module_id)
            if m is not None and m.isOnline():
                m.delayedPulse(delay, duration)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoRELclose(self) -> None:
        _log.debug('yoctoRELclose')
        self.aw.ser.YOCTOrelays = []
        try:
            YAPI.FreeAPI()
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

###

    # module_id is a string that is either None, a module serial number or a module logical name
    def getYoctoPOWER(self, module_id:str|None) -> 'YPower|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoPOWERattach(%s)',module_id)
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_power import YPower
        if module_id is None:
            power = YPower.FirstPower()
            if power is None:
                return None
            m = power.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOpower = YPower.FindPower(target + '.power')
        module = theYOCTOpower.get_module()
        module.isOnline()
        if theYOCTOpower.isOnline():
            return theYOCTOpower
        return None

    def yoctoPowerReset(self, module_id:str|None = None) -> None:
        _log.debug('yoctoPowerReset(%s)',module_id)
        try:
            m = self.getYoctoPOWER(module_id)
            if m is not None and m.isOnline():
                m.reset()
                _log.debug('yoctoPowerReset suceeded')
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

#--- Yoctopuce Servo Output
#  supporting
#     5 channel Yocto-Servo
#  commands:
#      enabled(c,b[,sn])
#      move(c,p[,t][,sn])
#      neutral(c,n[,sn])
#      range(c,r[,sn])
#    with c the channel, delay and duration in milliseconds, sn the option module serial number or its logical name as string

    # module_id is a string that is either None, a module serial number or a module logical name
    # it is assumed that the modules two channels do not have custom function names different from
    # relay1, relay2,...
    def yoctoSERVOattach(self, c:int, module_id:str|None) -> 'YServo|None': # type:ignore[no-any-unimported,unused-ignore]
        _log.debug('yoctoSERVOattach(%s,%s)',c,module_id)
        # check if Servo object for channel c and module_id is already attached
        servos = self.aw.ser.YOCTOservos
        m = next((x for x in servos if
                x.get_functionId() == 'servo'+str(c) and
                (module_id is None or module_id == x.get_serialNumber() or module_id == x.get_logicalName())),
                None)
        if m is not None:
            return m
        # the module/channel is not yet attached search for it
        self.YOCTOimportLIB() # first import the lib
        from yoctopuce.yocto_servo import YServo
        if module_id is None:
            srv = YServo.FirstServo()
            if srv is None:
                return None
            m = srv.get_module()
            target = m.get_serialNumber()
        else:
            target = module_id
        theYOCTOservo = YServo.FindServo(target + '.servo' + str(c))
        module = theYOCTOservo.get_module()
        module.isOnline()
        if theYOCTOservo.isOnline():
            self.aw.ser.YOCTOservos.append(theYOCTOservo) # pyright:ignore[reportUnknownArgumentType]
            return theYOCTOservo
        return None

    def yoctoSERVOenabled(self, c:int, b:bool, module_id:str|None = None) -> None:
        _log.debug('yoctoSERVOenabled(%s,%s,%s)',c,b,module_id)
        try:
            m = self.yoctoSERVOattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_enabled(b)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoSERVOposition(self, c:int, p:int, module_id:str|None = None) -> None:
        _log.debug('yoctoSERVOposition(%s,%s,%s)',c,p,module_id)
        try:
            m = self.yoctoSERVOattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_position(p)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoSERVOmove(self, c:int, p:int, t:int, module_id:str|None = None) -> None:
        _log.debug('yoctoSERVOmove(%s,%s,%s,%s)',c,p,t,module_id)
        try:
            m = self.yoctoSERVOattach(c,module_id)
            if m is not None and m.isOnline():
                m.move(p,t)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoSERVOneutral(self, c:int, n:int, module_id:str|None = None) -> None:
        _log.debug('yoctoSERVOmove(%s,%s,%s)',c,n,module_id)
        try:
            m = self.yoctoSERVOattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_neutral(n)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoSERVOrange(self, c:int, r:int, module_id:str|None = None) -> None:
        _log.debug('yoctoSERVOrange(%s,%s,%s)',c,r,module_id)
        try:
            m = self.yoctoSERVOattach(c,module_id)
            if m is not None and m.isOnline():
                m.set_range(r)
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def yoctoSERVOclose(self) -> None:
        _log.debug('yoctoSERVOclose')
        self.aw.ser.YOCTOservos = []
        try:
            YAPI.FreeAPI()
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

#-- Phidget Stepper Motor (only one supported for now)
    #  - Phidget STC1002 and STC1005 : 1 channels (control of one bipolar stepper motor)
# commands:
#       engaged(ch,state[,sn])    # engage channel
#       set(ch,pos[,sn])          # sets position
#       rescale(ch,rf,[,sn])      # sets rescalefactor

    def phidgetStepperAttach(self, channel:int, serial:str|None = None) -> None:
        if serial not in self.aw.ser.PhidgetStepperMotor:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                s,p = self.serialString2serialPort(serial)
                # try to attach a Phidget STC1005 module
                ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetStepper',DeviceID.PHIDID_STC1005,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                ports = 1
                # try to attach an Phidget STC1002 module
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetRCServo',DeviceID.PHIDID_STC1002,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1

                if ser is not None:
                    self.aw.ser.PhidgetStepperMotor[serial] = []
                    for i in range(ports):
                        stepper = Stepper()
                        if port is not None:
                            stepper.setHubPort(port)
                        stepper.setDeviceSerialNumber(ser)
                        stepper.setChannel(i)
                        if self.aw.qmc.phidgetRemoteOnlyFlag and self.aw.qmc.phidgetRemoteFlag:
                            stepper.setIsRemote(True)
                            stepper.setIsLocal(False)
                        self.aw.ser.PhidgetStepperMotor[serial].append(stepper)
        try:
            ch = self.aw.ser.PhidgetStepperMotor[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1500)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort())
                    if si is not None:
                        self.aw.ser.PhidgetStepperMotor[si] = self.aw.ser.PhidgetStepperMotor[None]
        except Exception: # pylint: disable=broad-except
            pass

    # sets rescalefactor
    def phidgetStepperRescale(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetStepperRescale(%s,%s,%s)',channel,value,serial)
        self.phidgetStepperAttach(channel,serial)
        if serial in self.aw.ser.PhidgetStepperMotor and len(self.aw.ser.PhidgetStepperMotor[serial])>channel:
            cast(Stepper, self.aw.ser.PhidgetStepperMotor[serial][channel]).setRescaleFactor(value)

    # sets position
    def phidgetStepperSet(self, channel:int, value:float, serial:str|None = None) -> None:
        _log.debug('phidgetStepperSet(%s,%s,%s)',channel,value,serial)
        self.phidgetStepperAttach(channel,serial)
        if serial in self.aw.ser.PhidgetStepperMotor and len(self.aw.ser.PhidgetStepperMotor[serial])>channel:
            cast(Stepper, self.aw.ser.PhidgetStepperMotor[serial][channel]).setTargetPosition(value)

    # engages channel
    def phidgetStepperEngaged(self, channel:int, state:bool, serial:str|None = None) -> None:
        _log.debug('phidgetStepperEngaged(%s,%s,%s)',channel,state,serial)
        self.phidgetStepperAttach(channel,serial)
        if serial in self.aw.ser.PhidgetStepperMotor and len(self.aw.ser.PhidgetStepperMotor[serial])>channel:
            cast(Stepper, self.aw.ser.PhidgetStepperMotor[serial][channel]).setEngaged(state)

    def phidgetStepperClose(self) -> None:
        _log.debug('phidgetStepperClose')
        for c in self.aw.ser.PhidgetStepperMotor:
            st = self.aw.ser.PhidgetStepperMotor[c]
            for i, _ in enumerate(st):
                try:
                    if st[i].getAttached():
                        cast(Stepper, st[i]).setEngaged(False)
                        self.phidgetOUTdetached(st[i])
                    st[i].close()
                except Exception: # pylint: disable=broad-except
                    pass
        self.aw.ser.PhidgetStepperMotor = {}

#--- Phidget RC (only one supported for now)
#  supporting up to 16 channels for the following RC Phidgets
    #  - Phidget RCC1000: 16 channels (RC Servo Phidget)
    #  - Phidget RCC1061: 8 channels (AdvancedServo 8-Motor)
    #  - Phidget RCC0004: 8 channels (AdvancedServo 8-Motor)
    #  - Phidget RCC1066: 1 channels (AdvancedServo 1-Motor)

#  commands:
#     pulse(ch,min,max[,sn]) # sets min/max pulse width
#     pos(ch,min,max[,sn])   # sets min/max position
#     engaged(ch,state[,sn]) # engage channel
#     set(ch,pos[,sn])       # sets position
#     ramp(ch,b[,sn])        # activates or deactivates the speed ramping state
#     volt(ch,v[,sn])        # set the voltage to one of 5, 6 or 7.4 in Volt
#     accel(ch,accel[,sn])   # set the acceleration
#     veloc(ch,v[,sn])       # set the velocity

    # serial: optional Phidget HUB serial number with optional port number as string of the form "<serial>[:<port>]"
    def phidgetRCattach(self, channel:int, serial:str|None = None) -> None:
        _log.debug('phidgetRCattach(%s,%s)',channel,serial)
        if serial not in self.aw.ser.PhidgetRCServo:
            if self.aw.qmc.phidgetManager is None:
                self.aw.qmc.startPhidgetManager()
            if self.aw.qmc.phidgetManager is not None:
                # try to attach an Phidget RCC1000 module
                s,p = self.serialString2serialPort(serial)
                ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetRCServo',DeviceID.PHIDID_RCC1000,
                            remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                ports = 16
                # try to attach an Phidget RCC0004 module
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetRCServo',DeviceID.PHIDID_RCC0004,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 8
                # try to attach an Phidget RCC1061 module
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetRCServo',DeviceID.PHIDID_1061,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 8
                # try to attach an Phidget RCC1066 module
                if ser is None:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget('PhidgetRCServo',DeviceID.PHIDID_1066,
                                    remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag,serial=s,hubport=p)
                    ports = 1
                if ser is not None:
                    self.aw.ser.PhidgetRCServo[serial] = []
                    for i in range(ports):
                        rcservo = RCServo()
                        if port is not None:
                            rcservo.setHubPort(port)
                        rcservo.setDeviceSerialNumber(ser)
                        rcservo.setChannel(i)
                        if self.aw.qmc.phidgetRemoteOnlyFlag and self.aw.qmc.phidgetRemoteFlag:
                            rcservo.setIsRemote(True)
                            rcservo.setIsLocal(False)
                        self.aw.ser.PhidgetRCServo[serial].append(rcservo)
        try:
            ch = self.aw.ser.PhidgetRCServo[serial][channel]
            ch.setOnAttachHandler(self.phidgetOUTattached)
            ch.setOnDetachHandler(self.phidgetOUTdetached)
            if not ch.getAttached():
                if self.aw.qmc.phidgetRemoteFlag:
                    ch.openWaitForAttachment(3000)
                else:
                    ch.openWaitForAttachment(1500)
                if serial is None and ch.getAttached():
                    # we make this also accessible via its serial number + port
                    si = self.serialPort2serialString(ch.getDeviceSerialNumber(),ch.getHubPort())
                    if si is not None:
                        self.aw.ser.PhidgetRCServo[si] = self.aw.ser.PhidgetRCServo[None]
        except Exception: # pylint: disable=broad-except
            pass

    # sets min/max pulse width
    def phidgetRCpulse(self, channel:int, min_pulse:int, max_pulse:int, serial:str|None = None) -> None:
        _log.debug('phidgetRCpulse(%s,%s,%s,%s)',channel,min_pulse,max_pulse,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            servo:RCServo = cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel])
            servo.setMinPulseWidth(min_pulse)
            servo.setMaxPulseWidth(max_pulse)

    # sets min/max position
    def phidgetRCpos(self, channel:int, min_pos:float, max_pos:float, serial:str|None = None) -> None:
        _log.debug('phidgetRCpos(%s,%s,%s,%s)',channel,min_pos,max_pos,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            servo:RCServo = cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel])
            servo.setMinPosition(min_pos)
            servo.setMaxPosition(max_pos)

    # engage channel
    def phidgetRCengaged(self, channel:int, state:bool, serial:str|None = None) -> None:
        _log.debug('phidgetRCengaged(%s,%s,%s)',channel,state,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setEngaged(state)

    # sets position
    def phidgetRCset(self, channel:int, position:float, serial:str|None = None) -> None:
        _log.debug('phidgetRCset(%s,%s,%s)',channel,position,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setTargetPosition(position)

    # set speed rampling state per channel
    def phidgetRCspeedRamping(self, channel:int, state:bool, serial:str|None = None) -> None:
        _log.debug('phidgetRCspeedRamping(%s,%s,%s)',channel,state,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setSpeedRampingState(state)

    # set voltage per channel
    def phidgetRCvoltage(self, channel:int, volt:float, serial:str|None = None) -> None:
        _log.debug('phidgetRCvoltage(%s,%s,%s)',channel,volt,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            from Phidget22.RCServoVoltage import RCServoVoltage
            if volt>6:
                # set to 7.4V
                v = RCServoVoltage.RCSERVO_VOLTAGE_7_4V
            elif volt < 6:
                # set to 5V
                v = RCServoVoltage.RCSERVO_VOLTAGE_5V
            else:
                # set to 6V
                v = RCServoVoltage.RCSERVO_VOLTAGE_6V
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setVoltage(v)

    # sets acceleration
    def phidgetRCaccel(self, channel:int, accel:float, serial:str|None = None) -> None:
        _log.debug('phidgetRCaccel(%s,%s,%s)',channel,accel,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setAcceleration(accel)

    # sets velocity
    def phidgetRCveloc(self, channel:int, veloc:float, serial:str|None = None) -> None:
        _log.debug('phidgetRCveloc(%s,%s,%s)',channel,veloc,serial)
        self.phidgetRCattach(channel,serial)
        if serial in self.aw.ser.PhidgetRCServo and len(self.aw.ser.PhidgetRCServo[serial])>channel:
            cast(RCServo, self.aw.ser.PhidgetRCServo[serial][channel]).setVelocityLimit(veloc)

    def phidgetRCclose(self) -> None:
        _log.debug('phidgetRCclose')
        for c in self.aw.ser.PhidgetRCServo:
            rc = self.aw.ser.PhidgetRCServo[c]
            for i, _ in enumerate(rc):
                try:
                    if rc[i].getAttached():
                        cast(RCServo, rc[i]).setEngaged(False)
                        self.phidgetOUTdetached(rc[i])
                    rc[i].close()
                except Exception: # pylint: disable=broad-except
                    pass
        self.aw.ser.PhidgetRCServo = {}

#---

    def phidget1018SensorChanged(self, v:float, channel:int, idx:int, API:str) -> None:
        if self.PhidgetIO and len(self.PhidgetIO) > idx:
            if API == 'current' or (API == 'voltage' and not self.aw.qmc.phidget1018_ratio[channel]):
                v = v * self.aw.qmc.phidget1018valueFactor
            try:
                #### lock shared resources #####
                self.PhidgetIOsemaphores[channel].acquire(1)
                self.PhidgetIOvalues[channel].append((v,libtime.time()))
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            finally:
                if self.PhidgetIOsemaphores[channel].available() < 1:
                    self.PhidgetIOsemaphores[channel].release(1)

    def phidget1018getSensorReading(self, i:int, idx:int, deviceType:int, API:str='voltage') -> float:
        if self.PhidgetIO and len(self.PhidgetIO) > idx:
            if API != 'digital' and self.aw.qmc.phidget1018_async[i]:
                res:float|None = None
                try:
                    #### lock shared resources #####
                    self.PhidgetIOsemaphores[i].acquire(1)
                    now = libtime.time()
                    start_of_interval = now-self.aw.qmc.delay/1000
                    # 1. just consider async readings taken within the previous sampling interval
                    # and associate them with the (arrival) time since the begin of that interval
                    valid_readings = [(r,t - start_of_interval) for (r,t) in self.PhidgetIOvalues[i] if t > start_of_interval]
                    if len(valid_readings) > 0:
                        # 2. calculate the value
                        # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                        readings = [r for (r,t) in valid_readings]
                        weights = [t for (r,t) in valid_readings]
                        import wquantiles
                        r = wquantiles.median(numpy.array(readings),numpy.array(weights))
                        if r is not None:
                            res = float(r) # pyright: ignore[reportUnknownArgumentType]
                            # 3. consume old readings
                            self.PhidgetIOvalues[i] = []
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                    self.PhidgetIOvalues[i] = []
                finally:
                    if self.PhidgetIOsemaphores[i].available() < 1:
                        self.PhidgetIOsemaphores[i].release(1)
                if res is None:
                    if self.PhidgetIOlastvalues[i] == -1: # there is no last value yet, we take a sync value
                        if API == 'current':
                            res = float(cast(CurrentInput, self.PhidgetIO[idx]).getCurrent()) * self.aw.qmc.phidget1018valueFactor
                        elif API == 'frequency':
                            res = float(cast(FrequencyCounter, self.PhidgetIO[idx]).getFrequency())
                        elif self.aw.qmc.phidget1018_ratio[i] and deviceType != DeviceID.PHIDID_DAQ1400:
                            res = float(cast(VoltageRatioInput, self.PhidgetIO[idx]).getVoltageRatio())
                        else:
                            res = float(cast(VoltageInput, self.PhidgetIO[idx]).getVoltage()) * self.aw.qmc.phidget1018valueFactor
                        self.PhidgetIOlastvalues[i] = res # pyright: ignore[reportCallIssue, reportArgumentType]
                        return res # pyright: ignore[reportReturnType]
                    return self.PhidgetIOlastvalues[i] # return the previous result
                self.PhidgetIOlastvalues[i] = res
                return res
            if API == 'digital':
                return int(cast(DigitalInput, self.PhidgetIO[idx]).getState())
            if API == 'current':
                return float(cast(CurrentInput, self.PhidgetIO[idx]).getCurrent()) * self.aw.qmc.phidget1018valueFactor
            if API == 'frequency':
                return float(cast(FrequencyCounter, self.PhidgetIO[idx]).getFrequency())
            if self.aw.qmc.phidget1018_ratio[i] and deviceType != DeviceID.PHIDID_DAQ1400:
                return float(cast(VoltageRatioInput, self.PhidgetIO[idx]).getVoltageRatio())
            return float(cast(VoltageInput, self.PhidgetIO[idx]).getVoltage()) * self.aw.qmc.phidget1018valueFactor
        return -1

    def configure1018(self, deviceType:int, idx:int, API:str = 'voltage') -> None:
        # set data rates of all active inputs to 4ms
        if self.PhidgetIO is not None and len(self.PhidgetIO) > idx:
            # reset async values
            channel:int
            if deviceType in [DeviceID.PHIDID_HUB0000]:
                # on VINT HUBs we use the
                channel = self.PhidgetIO[idx].getHubPort()
            else:
                channel = self.PhidgetIO[idx].getChannel()
            # set rate
            try:
                if API != 'digital':
                    cast(VoltageInput|VoltageRatioInput|FrequencyCounter|CurrentInput, self.PhidgetIO[idx]).setDataInterval(self.aw.qmc.phidget1018_dataRates[channel])
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            # set VCP100x voltage range
            if deviceType in [DeviceID.PHIDID_VCP1000, DeviceID.PHIDID_VCP1001, DeviceID.PHIDID_VCP1002]:
                try:
                    voltageRangeIdx = self.aw.qmc.phidgetVCP100x_voltageRanges[channel]
#                    cast(VoltageInput, self.PhidgetIO[idx]).setVoltageRange(self.aw.qmc.phidgetVCP100x_voltageRangeValues[voltageRangeIdx])
                    from Phidget22.VoltageRange import VoltageRange
                    cast(VoltageInput, self.PhidgetIO[idx]).setVoltageRange(VoltageRange(self.aw.qmc.phidgetVCP100x_voltageRangeValues[voltageRangeIdx]))
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            # set the PowerSupply for the DAQ1400
            if deviceType == DeviceID.PHIDID_DAQ1400:
                try:
                    from Phidget22.PowerSupply import PowerSupply
                    power_idx = self.aw.qmc.phidgetDAQ1400_powerSupply
                    if power_idx == 0:
                        power = PowerSupply.POWER_SUPPLY_OFF
                    elif power_idx == 1:
                        power = PowerSupply.POWER_SUPPLY_12V
                    else: # power_idx == 2:
                        power = PowerSupply.POWER_SUPPLY_24V
                    cast(DigitalInput|VoltageInput|FrequencyCounter|CurrentInput, self.PhidgetIO[idx]).setPowerSupply(power)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            if API == 'voltage':
                if self.aw.qmc.phidget1018_async[channel]:
                    try:
                        if self.aw.qmc.phidget1018_ratio[channel] and deviceType != DeviceID.PHIDID_DAQ1400:
                            ct = max(min(float(self.aw.qmc.phidget1018_changeTriggers[channel]/100.0),
                                cast(VoltageRatioInput, self.PhidgetIO[idx]).getMaxVoltageRatioChangeTrigger()),
                                cast(VoltageRatioInput, self.PhidgetIO[idx]).getMinVoltageRatioChangeTrigger())
                            cast(VoltageRatioInput, self.PhidgetIO[idx]).setVoltageRatioChangeTrigger(ct)
                        else:
                            ct = max(min(float(
                                self.aw.qmc.phidget1018_changeTriggers[channel]/100.0),
                                cast(VoltageInput, self.PhidgetIO[idx]).getMaxVoltageChangeTrigger()),
                                cast(VoltageInput, self.PhidgetIO[idx]).getMinVoltageChangeTrigger())
                            cast(VoltageInput, self.PhidgetIO[idx]).setVoltageChangeTrigger(ct)
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                    if self.aw.qmc.phidget1018_ratio[channel] and deviceType != DeviceID.PHIDID_DAQ1400:
                        cast(VoltageRatioInput, self.PhidgetIO[idx]).setOnVoltageRatioChangeHandler(lambda _,t: self.phidget1018SensorChanged(t,channel,idx,API))
                    else:
                        cast(VoltageInput, self.PhidgetIO[idx]).setOnVoltageChangeHandler(lambda _,t: self.phidget1018SensorChanged(t,channel,idx,API))
                else:
                    if self.aw.qmc.phidget1018_ratio[channel] and deviceType != DeviceID.PHIDID_DAQ1400:
                        cast(VoltageRatioInput, self.PhidgetIO[idx]).setVoltageRatioChangeTrigger(0.0)
                    else:
                        cast(VoltageInput, self.PhidgetIO[idx]).setVoltageChangeTrigger(0.0)
                    if self.aw.qmc.phidget1018_ratio[channel] and deviceType != DeviceID.PHIDID_DAQ1400:
                        cast(VoltageRatioInput, self.PhidgetIO[idx]).setOnVoltageRatioChangeHandler(None)
                    else:
                        cast(VoltageInput, self.PhidgetIO[idx]).setOnVoltageChangeHandler(None)
            elif API == 'current':
                if self.aw.qmc.phidget1018_async[channel]:
                    ct = max(min(float(self.aw.qmc.phidget1018_changeTriggers[channel]/100.0),
                        cast(CurrentInput, self.PhidgetIO[idx]).getMaxCurrentChangeTrigger()),
                        cast(CurrentInput, self.PhidgetIO[idx]).getMinCurrentChangeTrigger())
                    cast(CurrentInput, self.PhidgetIO[idx]).setCurrentChangeTrigger(ct)
                    cast(CurrentInput, self.PhidgetIO[idx]).setOnCurrentChangeHandler(lambda _,t: self.phidget1018SensorChanged(t,channel,idx,API))
                else:
                    cast(CurrentInput, self.PhidgetIO[idx]).setCurrentChangeTrigger(0.0)
                    cast(CurrentInput, self.PhidgetIO[idx]).setOnCurrentChangeHandler(None)
            elif API == 'frequency':
                if deviceType == DeviceID.PHIDID_DAQ1400:
                    # set the InputMode for the DAQ1400
                    self.setDAQ1400inputMode(idx)
                if self.aw.qmc.phidget1018_async[channel]:
                    cast(FrequencyCounter, self.PhidgetIO[idx]).setOnFrequencyChangeHandler(lambda _,t: self.phidget1018SensorChanged(t,channel,idx,API))
                else:
                    cast(FrequencyCounter, self.PhidgetIO[idx]).setOnFrequencyChangeHandler(None)
            elif API == 'digital' and deviceType == DeviceID.PHIDID_DAQ1400:
                # set the InputMode for the DAQ1400
                self.setDAQ1400inputMode(idx)
            self.PhidgetIOvalues[channel] = []
            self.PhidgetIOlastvalues = [-1.0]*8

    def setDAQ1400inputMode(self, idx:int) -> None:
        if self.PhidgetIO is not None:
            try:
                from Phidget22.InputMode import InputMode
                mode_idx = self.aw.qmc.phidgetDAQ1400_inputMode
                if mode_idx == 0:
                    mode = InputMode.INPUT_MODE_NPN
                else: #if mode_idx == 1:
                    mode = InputMode.INPUT_MODE_PNP
                cast(FrequencyCounter|DigitalInput, self.PhidgetIO[idx]).setInputMode(mode)
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    def phidget1018attached(self, serial:int, port:int|None, className:str, deviceType:int, idx:int, API:str='voltage') -> None:
        _log.debug('phidget1018attached(%s,%s,%s,%s,%s,%s)',serial,port,className,deviceType,idx,API)
        try:
            self.configure1018(deviceType,idx,API)
            if self.PhidgetIO is not None and self.aw.qmc.phidgetManager is not None:
                channel:int = self.PhidgetIO[idx].getChannel()
                self.aw.qmc.phidgetManager.reserveSerialPort(serial,port,channel,className,deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    if deviceType == DeviceID.PHIDID_1011:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 2/2/2 attached'))
                    elif deviceType == DeviceID.PHIDID_HUB0000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 6/6/6 attached'))
                    elif deviceType == DeviceID.PHIDID_1010_1013_1018_1019:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 8/8/8 attached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1000 attached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1200:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1200 attached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1300:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1300 attached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1301:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1301 attached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1400:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1400 attached'))
                    elif deviceType == DeviceID.PHIDID_VCP1000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1000 attached'))
                    elif deviceType == DeviceID.PHIDID_VCP1001:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1001 attached'))
                    elif deviceType == DeviceID.PHIDID_VCP1002:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1002 attached'))
                    else:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO attached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    def phidget1018detached(self,serial:int, port:int|None, className:str, deviceType:int, idx:int) -> None:
        _log.debug('phidget1018detached(%s,%s,%s,%s,%s)',serial,port,className,deviceType,idx)
        try:
            if self.PhidgetIO is not None and self.aw.qmc.phidgetManager is not None:
                channel:int = self.PhidgetIO[idx].getChannel()
                self.aw.qmc.phidgetManager.releaseSerialPort(serial,port,channel,className,deviceType,remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if channel == 0:
                    if deviceType == DeviceID.PHIDID_1011:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 2/2/2 detached'))
                    elif deviceType == DeviceID.PHIDID_HUB0000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 6/6/6 detached'))
                    elif deviceType == DeviceID.PHIDID_1010_1013_1018_1019:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO 8/8/8 detached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1000 detached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1200:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1200 detached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1300:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1300 detached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1301:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1301 detached'))
                    elif deviceType == DeviceID.PHIDID_DAQ1400:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget DAQ1400 detached'))
                    elif deviceType == DeviceID.PHIDID_VCP1000:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1000 detached'))
                    elif deviceType == DeviceID.PHIDID_VCP1001:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1001 detached'))
                    elif deviceType == DeviceID.PHIDID_VCP1002:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget VCP1002 detached'))
                    else:
                        self.aw.sendmessage(QApplication.translate('Message','Phidget IO detached'))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)

    # mode = 0 for probe 1 and 2; mode = 1 for probe 3 and 4; mode 2 for probe 5 and 6; mode 3 for probe 7 and 8
    # access of the VoltageInput, DigitalInput or VoltageRatioInput for the following IO Phidgets
    #  - Phidget IO 8/8/8 (1010,1013,1018,1019,SBC): DeviceID.PHIDID_1010_1013_1018_1019
    #  - Phidget IO 6/6/6 (HUB0000): DeviceID.PHIDID_HUB0000
    #  - Phidget IO 2/2/2 (1011): DeviceID.PHIDID_1011
    #  - Phidget DAQ1000 8x VoltageInput: PHIDID_DAQ1000
    #  - Phidget DAQ1200 4xDigitalInput: PHIDID_DAQ1200
    #  - Phidget DAQ1300 4xDigitalInput: PHIDID_DAQ1300
    #  - Phidget DAQ1301 16xDigitalInput: PHIDID_DAQ1301 (only first 8 channels supported)
    #  - Phidget DAQ1400 Current/Frequency/Digital/VOLTAGE: PHIDID_DAQ1400
    #  - Phidget VCP1000: PHIDID_VCP1000 (20-bit ±40V Voltage Input Phidget; ±312mV, ±40V)
    #  - Phidget VCP1001: PHIDID_VCP1001 (±40V Voltage Input Phidget; ±5V, ±15V or ±40V)
    #  - Phidget VCP1002: PHIDID_VCP1002 (±1V Voltage Input Phidget; ±10mV -- ±1V)

    # the API parameter is one of "voltage", "digital", "current", "frequency"
    # if single is set, only the first channel of the two is allocated
    def PHIDGET1018values(self, deviceType:int = 6, #='DeviceID.PHIDID_1010_1013_1018_1019',
            mode:int = 0, API:str = 'voltage', retry:bool = True, single:bool = False) -> tuple[float, float]:
        try:
            if self.PhidgetIO is None and self.aw.qmc.phidgetManager is not None:
                ser:int|None = None
                port:int|None = None
                if API == 'digital':
                    tp = 'PhidgetDigitalInput'
                elif API == 'current':
                    tp = 'PhidgetCurrentInput'
                elif API == 'frequency':
                    tp = 'PhidgetFrequencyCounter'
                elif self.aw.qmc.phidget1018_ratio[mode*2] and deviceType != DeviceID.PHIDID_DAQ1400:
                    tp = 'PhidgetVoltageRatioInput'
                else:
                    tp = 'PhidgetVoltageInput'
                if mode == 0:
                    # we scan for available main device
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(tp,deviceType,0,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                elif mode == 1:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(tp,deviceType,2,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                elif mode == 2:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(tp,deviceType,4,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                elif mode == 3:
                    ser,port = self.aw.qmc.phidgetManager.getFirstMatchingPhidget(tp,deviceType,6,
                        remote=self.aw.qmc.phidgetRemoteFlag,remoteOnly=self.aw.qmc.phidgetRemoteOnlyFlag)
                if ser is not None:
                    if API == 'digital':
                        self.PhidgetIO = [DigitalInput(),DigitalInput()]
                    elif API == 'current':
                        self.PhidgetIO = [CurrentInput(),CurrentInput()]
                    elif API == 'frequency':
                        self.PhidgetIO = [FrequencyCounter(),FrequencyCounter()]
                    else: # voltage
                        ch1: VoltageInput|VoltageRatioInput
                        ch2: VoltageInput|VoltageRatioInput
                        if self.aw.qmc.phidget1018_ratio[mode*2] and deviceType != DeviceID.PHIDID_DAQ1400:
                            ch1 = VoltageRatioInput()
                        else:
                            ch1 = VoltageInput()
                        if self.aw.qmc.phidget1018_ratio[mode*2+1] and deviceType != DeviceID.PHIDID_DAQ1400:
                            ch2 = VoltageRatioInput()
                        else:
                            ch2 = VoltageInput()
                        self.PhidgetIO = [ch1,ch2]
                    try:
                        if len(self.PhidgetIO)>0:
                            self.PhidgetIO[0].setOnAttachHandler(lambda _:self.phidget1018attached(ser,port,tp,deviceType,0,API))
                            self.PhidgetIO[0].setOnDetachHandler(lambda _:self.phidget1018detached(ser,port,tp,deviceType,0))
                        if deviceType != DeviceID.PHIDID_DAQ1400 and not single and len(self.PhidgetIO)>1:
                            self.PhidgetIO[1].setOnAttachHandler(lambda _:self.phidget1018attached(ser,port,tp,deviceType,1,API))
                            self.PhidgetIO[1].setOnDetachHandler(lambda _:self.phidget1018detached(ser,port,tp,deviceType,1))
                        if deviceType in [DeviceID.PHIDID_HUB0000]:
                            # we are looking to attach a HUB port
                            if len(self.PhidgetIO)>0:
                                self.PhidgetIO[0].setIsHubPortDevice(True)
                            if len(self.PhidgetIO)>1:
                                self.PhidgetIO[1].setIsHubPortDevice(True)
                            # on VINT HUB devices we have to set the port
                            if len(self.PhidgetIO)>0:
                                self.PhidgetIO[0].setHubPort(mode*2)
                            if len(self.PhidgetIO)>1:
                                self.PhidgetIO[1].setHubPort(mode*2+1)
                        else:
                            if len(self.PhidgetIO)>0:
                                self.PhidgetIO[0].setChannel(mode*2)
                            if len(self.PhidgetIO)>1:
                                self.PhidgetIO[1].setChannel(mode*2+1)
                            if port is not None:
                                if len(self.PhidgetIO)>0:
                                    self.PhidgetIO[0].setHubPort(port)
                                if len(self.PhidgetIO)>1:
                                    self.PhidgetIO[1].setHubPort(port)
                        if self.aw.qmc.phidgetRemoteFlag:
                            self.addPhidgetServer()
                        self.PhidgetIO[0].setDeviceSerialNumber(ser)
                        try:
                            if len(self.PhidgetIO)>0:
                                self.PhidgetIO[0].open() #.openWaitForAttachment(timeout)
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.PhidgetIO[1].setDeviceSerialNumber(ser)
                        if deviceType != DeviceID.PHIDID_DAQ1400 and not single and len(self.PhidgetIO)>1:
                            try:
                                self.PhidgetIO[1].open() #.openWaitForAttachment(timeout)
                            except Exception: # pylint: disable=broad-except
                                pass
                        # we need to give this device a bit time to attach, otherwise it will be considered for another Artisan channel of the same type
                        if self.aw.qmc.phidgetRemoteOnlyFlag:
                            libtime.sleep(.8)
                        else:
                            libtime.sleep(.5)
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                        #_, _, exc_tb = sys.exc_info()
                        #self.aw.qmc.adderror((QApplication.translate("Error Message","Exception:") + " PHIDGET1018values() {0}").format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
                        try:
                            if self.PhidgetIO and self.PhidgetIO[0].getAttached():
                                self.PhidgetIO[0].close()
                            if self.PhidgetIO and len(self.PhidgetIO)> 1 and self.PhidgetIO[1].getAttached():
                                self.PhidgetIO[1].close()
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.PhidgetIO = None
                        self.PhidgetIOvalues = [[], [], [], [], [], [], [], []]
                        self.PhidgetIOlastvalues = [-1.0]*8
            if deviceType == DeviceID.PHIDID_DAQ1400 and self.PhidgetIO is not None and self.PhidgetIO and self.PhidgetIO[0].getAttached():
                probe:float = -1
                try:
                    probe = self.phidget1018getSensorReading(0,0,deviceType,API)
                except PhidgetException:
                    pass  # the value might be still unknown. This can happen right after attach.
                except Exception: # pylint: disable=broad-except
                    pass
                return probe, -1
            if deviceType != DeviceID.PHIDID_DAQ1400 and self.PhidgetIO is not None and self.PhidgetIO and len(self.PhidgetIO)>1 and self.PhidgetIO[0].getAttached() and (single or self.PhidgetIO[1].getAttached()):
                probe1:float = -1.
                probe2:float = -1.
                try:
                    probe1 = self.phidget1018getSensorReading(mode*2,0,deviceType,API)
                except PhidgetException:
                    pass  # the value might be still unknown. This can happen right after attach.
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                if not single:
                    try:
                        probe2 = self.phidget1018getSensorReading(mode*2 + 1,1,deviceType,API)
                    except PhidgetException:
                        pass  # the value might be still unknown. This can happen right after attach.
                    except Exception as e: # pylint: disable=broad-except
                        _log.exception(e)
                return probe1, probe2
            if retry:
                libtime.sleep(0.1)
                return self.PHIDGET1018values(deviceType,mode,API,False)
            return -1,-1
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            try:
                if self.PhidgetIO and self.PhidgetIO[0].getAttached():
                    self.PhidgetIO[0].close()
                if not single and self.PhidgetIO and len(self.PhidgetIO)> 1 and self.PhidgetIO[1].getAttached():
                    self.PhidgetIO[1].close()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            self.PhidgetIO = None
            self.PhidgetIOlastvalues = [-1.0]*8
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' PHIDGET1018values() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1

#---

    # given the YOCTOsensor, return the first of the given mode
    #   mode=0 => Yocto-Thermocouple
    #   mode=1 => Yocto-Pt100
    #   mode=2 => Yocto-IR
    #   mode=3 => Yocto-Meteo
    #   mode=4 => Yocto-4-20mA-Rx (works also for the Yocto-0-10V-Rx, the Yocto-milliVolt-Rx and the Yocto-Serial)
    # that is not in the list of already connected ones
    # if productName is given, the results are filtered by productName (has to be set with mode=4 to discriminate)
    def getNextYOCTOsensorOfType(self,  # type:ignore[no-any-unimported] # pyright: ignore[reportUnknownParameterType]
                    mode:int,
                    connected_yoctos:list[str],
                    YOCTOsensor:'YGenericSensor|YPower|YVoltage|YCurrent|YSensor|YTemperature|None', # pyright: ignore[reportUnknownParameterType]
                    productNameFilter:str|None = None) -> 'YGenericSensor|YPower|YVoltage|YCurrent|YSensor|YTemperature|None':
        if YOCTOsensor is not None:
            productName:str|None = YOCTOsensor.get_module().get_productName()
            if (productName is not None and YOCTOsensor.get_hardwareId() not in connected_yoctos) and  \
                ((mode == 0 and productName.startswith('Yocto-Thermocouple')) or (mode == 1 and productName.startswith('Yocto-PT100')) or \
                 (mode == 2 and productName.startswith('Yocto-Temperature-IR')) or \
                 (mode == 3 and productName.startswith('Yocto-Meteo')) or \
                 (mode == 4 and productNameFilter is not None and productName.startswith(productNameFilter)) or # pyrefly: ignore[bad-argument-type] # pyright: ignore[reportArgumentType]
                 (mode in {5, 6, 7, 8} and productName.startswith('Yocto-Watt')) or \
                 (mode == 9)):
                return YOCTOsensor
            if mode == 4:
                from yoctopuce.yocto_genericsensor import YGenericSensor
                return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YGenericSensor.nextGenericSensor(cast(YGenericSensor, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported]
            if mode in {5, 6}:
                from yoctopuce.yocto_power import YPower
                return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YPower.nextPower(cast(YPower, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported]
            if mode == 7:
                from yoctopuce.yocto_voltage import YVoltage
                return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YVoltage.nextVoltage(cast(YVoltage, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported]
            if mode == 8:
                from yoctopuce.yocto_current import YCurrent
                return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YCurrent.nextCurrent(cast(YCurrent, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported]
            if mode == 9:
                from yoctopuce.yocto_api import YSensor
                return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YSensor.nextSensor(cast(YSensor, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported] # ty:ignore[redundant-cast]
            from yoctopuce.yocto_temperature import YTemperature
            return self.getNextYOCTOsensorOfType(mode,connected_yoctos,YTemperature.nextTemperature(cast(YTemperature, YOCTOsensor)),productNameFilter) # type:ignore[no-any-unimported]
        return None

    def YOCTOimportLIB(self) -> None:
        errmsg=YRefParam()
        if not self.YOCTOlibImported:
            # import Yoctopuce Python library (installed form PyPI)
            #self.aw.sendmessage(str(errmsg))
            YAPI.DisableExceptions()
        try:
            if self.aw.qmc.yoctoRemoteFlag:
                YAPI.RegisterHub(self.aw.qmc.yoctoServerID,errmsg)
            else:
                YAPI.RegisterHub('usb', errmsg)
            self.YOCTOlibImported = True
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            self.aw.sendmessage(str(e))

    def yoctoTimedCallback(self,_:Callable[[], None] , measure:'YMeasure', channel:int) -> None:  # type:ignore[no-any-unimported,unused-ignore]
        try:
            #### lock shared resources #####
            self.YOCTOsemaphores[channel].acquire(1)
            self.YOCTOvalues[channel].append((measure.get_averageValue(),libtime.time()))
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        finally:
            if self.YOCTOsemaphores[channel].available() < 1:
                self.YOCTOsemaphores[channel].release(1)

    # mode = 0 for 2x thermocouple model; mode = 1 for 1x PT100 type probe; mode = 2 for IR sensor; mode = 4 for supported Yocto-Generics,
    #   (like Yocto-4-20mA-Rx, Yocto-0-10V-Rx, Yocto-milliVolt-Rx and Yocto-Serial)
    #   productNameFilter if given is used to filter Yocto-Generic modules by product name
    # mode = 5 for Yocto Watt Power; current value and meter
    # mode = 6 for Yocto Watt Energy; deliveredEnergyMeter and receivedEnergyMeter
    # mode = 7 for Yocto Watt Voltage; voltage1 and voltage2
    # mode = 8 for Yocto Watt Current; current1 and current2
    # mode = 9 for Yocto Sensor (any); connects to the first two free sensor channels
    def YOCTOtemperatures(self, mode:int = 0, productNameFilter:str|None = None) -> tuple[float, float]:
        try:
            if self.YOCTOsensor is None:
                self.YOCTOimportLIB()
                try:
                    YAPI.DisableExceptions()
                    # already connected YOCTO sensor channels?
                    connected_yoctos:list[str] = []
                    # check for connected main device
                    if self.aw.ser.YOCTOsensor is not None:
                        if self.aw.ser.YOCTOchan1 is not None and self.aw.ser.YOCTOchan1.isOnline():
                            connected_yoctos.append(self.aw.ser.YOCTOchan1.get_hardwareId())
                        if self.aw.ser.YOCTOchan2 is not None and self.aw.ser.YOCTOchan2.isOnline():
                            connected_yoctos.append(self.aw.ser.YOCTOchan2.get_hardwareId())
                    # check for connected extra devices
                    for s in self.aw.extraser:
                        if s.YOCTOsensor is not None:
                            if s.YOCTOchan1 is not None and s.YOCTOchan1.isOnline():
                                connected_yoctos.append(s.YOCTOchan1.get_hardwareId())
                            if s.YOCTOchan2 is not None and s.YOCTOchan2.isOnline():
                                connected_yoctos.append(s.YOCTOchan2.get_hardwareId())
                    # search for the next one of the required type, but not yet connected
                    if mode == 4:
                        from yoctopuce.yocto_genericsensor import YGenericSensor
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YGenericSensor.FirstGenericSensor(),productNameFilter) # pyright:ignore[reportUnknownArgumentType]
                    elif mode == 5:
                        from yoctopuce.yocto_power import YPower
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YPower.FirstPower()) # pyright:ignore[reportUnknownArgumentType]
                    elif mode == 6:
                        # NOTE: as we do not know which functions (mode 5 or 6) are used per power module, we restrict the "Energy" function to report always for the first connected unit only
                        from yoctopuce.yocto_power import YPower # zuban: ignore[no-redef]
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,[],YPower.FirstPower()) # pyright:ignore[reportUnknownArgumentType]
                    elif mode == 7:
                        from yoctopuce.yocto_voltage import YVoltage
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YVoltage.FirstVoltage()) # pyright:ignore[reportUnknownArgumentType]
                    elif mode == 8:
                        from yoctopuce.yocto_current import YCurrent
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YCurrent.FirstCurrent()) # pyright:ignore[reportUnknownArgumentType]
                    elif mode == 9:
                        from yoctopuce.yocto_api import YSensor
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YSensor.FirstSensor()) # pyright:ignore[reportUnknownArgumentType]
                    else:
                        from yoctopuce.yocto_temperature import YTemperature
                        self.YOCTOsensor = self.getNextYOCTOsensorOfType(mode,connected_yoctos,YTemperature.FirstTemperature()) # pyright:ignore[reportUnknownArgumentType]

                    yocto_res = 0.0001 # while 0.001 seems to be the maximum accepted (equal to raw resolution), but just returning mostly 2 decimals (as the regular reading is still rounded by that one decimal)!?
                    if mode in {0, 2} and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        serial = self.YOCTOsensor.get_module().get_serialNumber()
                        from yoctopuce.yocto_temperature import YTemperature  # zuban: ignore[no-redef]
                        self.YOCTOchan1 = YTemperature.FindTemperature(serial + '.temperature1')
                        self.YOCTOchan2 = YTemperature.FindTemperature(serial + '.temperature2')
                        if mode == 0:
                            self.aw.sendmessage(f"{QApplication.translate('Message','Yocto Thermocouple attached')} ({self.YOCTOsensor.get_serialNumber()})")
                        elif mode == 2:
                            self.aw.sendmessage(f"{QApplication.translate('Message','Yocto IR attached')} ({self.YOCTOsensor.get_serialNumber()})")
                        # increase the resolution
                        try:
                            if self.YOCTOchan1 is not None:
                                self.YOCTOchan1.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        try:
                            if self.YOCTOchan2 is not None:
                                self.YOCTOchan2.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        # get units
                        try:
                            if self.YOCTOchan1 is not None:
                                unit1:str = cast(str, self.YOCTOchan1.get_unit())
                                if len(unit1) > 0 and unit1[-1] != 'C':
                                    self.aw.qmc.YOCTOchan1Unit = 'F'
                                else:
                                    self.aw.qmc.YOCTOchan1Unit = 'C'
                            if self.YOCTOchan2 is not None:
                                unit2:str = cast(str, self.YOCTOchan2.get_unit())
                                if len(unit2) > 0 and unit2[-1] != 'C':
                                    self.aw.qmc.YOCTOchan2Unit = 'F'
                                else:
                                    self.aw.qmc.YOCTOchan2Unit = 'C'
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                        if self.aw.qmc.YOCTO_dataRate > 1000:
                            reportFrequency = '60/m' # in this mode the average of a measurements over the last second is returned
                        else:
                            reportFrequency = f'{round(1000/self.aw.qmc.YOCTO_dataRate)}/s'   # 30/s => 30ms
                            # if reportFrequency is set to "1/s", every second the last measurement sampled by the device is returned
                            # note that this is different from "60/m" which returns an average over many values

                        if self.YOCTOchan1 is not None:
                            if self.aw.qmc.YOCTO_async[0]:
                                self.YOCTOchan1.set_reportFrequency(reportFrequency)
                                self.YOCTOchan1.registerTimedReportCallback(lambda fct, measure: self.yoctoTimedCallback(fct, measure, 0))  # pyright:ignore[reportUnknownArgumentType]
                            else:
                                self.YOCTOchan1.registerTimedReportCallback(lambda *_:None)
                        if self.YOCTOchan2 is not None:
                            if self.aw.qmc.YOCTO_async[0]: # flag for channel 1 is ignored and only that of channel 0 is respected for both channels
                                self.YOCTOchan2.set_reportFrequency(reportFrequency)
                                self.YOCTOchan2.registerTimedReportCallback(lambda fct,measure: self.yoctoTimedCallback(fct,measure,1)) # pyright:ignore[reportUnknownArgumentType]
                            else:
                                self.YOCTOchan2.registerTimedReportCallback(lambda *_:None)
                        if self.aw.qmc.YOCTO_async[0]:# or self.aw.qmc.YOCTO_async[1]: # flag for channel 1 is ignored and only that of channel 0 is respected for both channels
                            if self.YOCTOthread is None:
                                self.YOCTOthread = YoctoThread()
                            self.YOCTOthread.start()
                    elif mode == 1 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_temperature import YTemperature  # zuban: ignore[no-redef]
                        serial = self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YTemperature.FindTemperature(serial + '.temperature')
                        self.YOCTOchan2 = None

                        self.aw.sendmessage(f"{QApplication.translate('Message','Yocto PT100 attached')} ({self.YOCTOsensor.get_serialNumber()})")
                        # increase the resolution
                        try:
                            self.YOCTOsensor.set_resolution(yocto_res)
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                        try:
                            self.YOCTOsensor.set_resolution(yocto_res)
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                        # get units
                        try:
                            unit:str = self.YOCTOsensor.get_unit()
                            if len(unit) > 0 and unit[-1] != 'C':  # pyright:ignore[reportUnknownArgumentType]
                                self.aw.qmc.YOCTOchanUnit = 'F'
                            else:
                                self.aw.qmc.YOCTOchanUnit = 'C'
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                        if self.aw.qmc.YOCTO_async[0]:
                            if self.aw.qmc.YOCTO_dataRate > 1000:
                                reportFrequency = '60/m' # in this mode the average of a measurements over the last second is returned
                            else:
                                reportFrequency = f'{round(1000/self.aw.qmc.YOCTO_dataRate)}/s'   # 30/s => 30ms
                                # if reportFrequency is set to "1/s", every second the last measurement sampled by the device is returned
                                # note that this is different from "60/m" which returns an average over many values
                            self.YOCTOsensor.set_reportFrequency(reportFrequency)
                            self.YOCTOsensor.registerTimedReportCallback(lambda fct,measure: self.yoctoTimedCallback(fct, measure, 0)) # pyright:ignore[reportUnknownArgumentType]
                            if self.YOCTOthread is None:
                                self.YOCTOthread = YoctoThread()
                            self.YOCTOthread.start()
                    elif mode == 4 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_genericsensor import YGenericSensor  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YGenericSensor.FindGenericSensor(serial + '.genericSensor1')
                        self.YOCTOchan2 = YGenericSensor.FindGenericSensor(serial + '.genericSensor2')
                        if productNameFilter is not None:
                            self.aw.sendmessage(QApplication.translate('Message',f'{productNameFilter} attached'))
                        else:
                            self.aw.sendmessage(QApplication.translate('Message','Yocto Sensor attached'))
                    elif mode == 5 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_power import YPower  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YPower.FindPower(serial + '.power')
                        self.YOCTOchan2 = None
                        self.aw.sendmessage(QApplication.translate('Message','Yocto Watt Power attached'))
                    elif mode == 6 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_power import YPower  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YPower.FindPower(serial + '.power')
                        self.YOCTOchan2 = None
                        self.aw.sendmessage(QApplication.translate('Message','Yocto Watt Energy attached'))
                    elif mode == 7 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_voltage import YVoltage  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YVoltage.FindVoltage(serial + '.voltage1')
                        self.YOCTOchan2 = YVoltage.FindVoltage(serial + '.voltage2')
                        # increase the resolution
                        try:
                            if self.YOCTOchan1 is not None:
                                self.YOCTOchan1.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        try:
                            if self.YOCTOchan2 is not None:
                                self.YOCTOchan2.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.aw.sendmessage(QApplication.translate('Message','Yocto Watt Voltage attached'))
                    elif mode == 8 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_current import YCurrent  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = YCurrent.FindCurrent(serial + '.current1')
                        self.YOCTOchan2 = YCurrent.FindCurrent(serial + '.current2')
                        # increase the resolution
                        try:
                            if self.YOCTOchan1 is not None:
                                self.YOCTOchan1.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        try:
                            if self.YOCTOchan2 is not None:
                                self.YOCTOchan2.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.aw.sendmessage(QApplication.translate('Message','Yocto Watt Current attached'))
                    elif mode == 9 and self.YOCTOsensor is not None and self.YOCTOsensor.isOnline():
                        from yoctopuce.yocto_api import YSensor  # zuban: ignore[no-redef]
                        serial=self.YOCTOsensor.get_module().get_serialNumber()
                        self.YOCTOchan1 = self.YOCTOsensor
                        self.YOCTOchan2 = YSensor.nextSensor(self.YOCTOsensor)
                        # increase the resolution
                        try:
                            self.YOCTOchan1.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        try:
                            if self.YOCTOchan2 is not None:
                                self.YOCTOchan2.set_resolution(yocto_res)
                        except Exception: # pylint: disable=broad-except
                            pass
                        self.aw.sendmessage(QApplication.translate('Message','Yocto Sensor attached'))
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                    if self.YOCTOthread is not None:
                        self.YOCTOthread.join()
                        self.YOCTOthread = None
            probe1:float = -1
            probe2:float = -1
            if mode in {0, 2}:
                try:
                    if self.aw.qmc.YOCTO_async[0]:
                        try:
                            #### lock shared resources #####
                            self.YOCTOsemaphores[0].acquire(1)
                            now = libtime.time()
                            start_of_interval = now-self.aw.qmc.delay/1000
                            # 1. just consider async readings taken within the previous sampling interval
                            # and associate them with the (arrival) time since the begin of that interval
                            valid_readings = [(r,t - start_of_interval) for (r,t) in self.YOCTOvalues[0] if t > start_of_interval]
                            if len(valid_readings) > 0:
                                # 2. calculate the value
                                # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                                readings = [r for (r,t) in valid_readings]
                                weights = [t for (r,t) in valid_readings]
                                import wquantiles
                                probe1 = float(wquantiles.median(numpy.array(readings),numpy.array(weights))) # type:ignore[arg-type, unused-ignore] # pyright: ignore[reportArgumentType]
                                # 3. consume old readings
                                self.YOCTOvalues[0] = []
#                            if len(self.YOCTOvalues[0]) > 0:
##                                probe1 = numpy.average(self.YOCTOvalues[0])
#                                probe1 = numpy.median(self.YOCTOvalues[0])
#                                self.YOCTOvalues[0] = self.YOCTOvalues[0][-max(1,round((self.aw.qmc.delay/self.aw.qmc.YOCTO_dataRate))):]
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                            self.YOCTOvalues[0] = []
                        finally:
                            if self.YOCTOsemaphores[0].available() < 1:
                                self.YOCTOsemaphores[0].release(1)
                        if len(self.YOCTOlastvalues)>0:
                            if probe1 == -1:
                                probe1 = self.YOCTOlastvalues[0]
                            else:
                                self.YOCTOlastvalues[0] = probe1
                    if probe1 == -1 and self.YOCTOchan1 and self.YOCTOchan1.isOnline():
                        probe1 = cast(float, self.YOCTOchan1.get_currentValue()) # pyrefly:ignore[redundant-cast]
                    if probe1 != -1:
                        if mode == 2:
                            # we average this module temperature channel for the IR module to remove noise
                            if self.YOCTOtempIRavg is None:
                                self.YOCTOtempIRavg = probe1
                            else:
                                self.YOCTOtempIRavg = (20* self.YOCTOtempIRavg + probe1) / 21.0
                                probe1 = self.YOCTOtempIRavg
                        # convert temperature scale
                        if self.aw.qmc.YOCTOchan1Unit == 'C' and self.aw.qmc.mode == 'F':
                            probe1 = fromCtoFstrict(probe1)
                        elif self.aw.qmc.YOCTOchan1Unit == 'F' and self.aw.qmc.mode == 'C':
                            probe1 = fromFtoCstrict(probe1)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                try:
                    if self.aw.qmc.YOCTO_async[0]: # flag for channel 1 is ignored and only that of channel 0 is respected for both channels
                        try:
                            #### lock shared resources #####
                            self.YOCTOsemaphores[1].acquire(1)
                            now = libtime.time()
                            start_of_interval = now-self.aw.qmc.delay/1000
                            # 1. just consider async readings taken within the previous sampling interval
                            # and associate them with the (arrival) time since the begin of that interval
                            valid_readings = [(r,t - start_of_interval) for (r,t) in self.YOCTOvalues[1] if t > start_of_interval]
                            if len(valid_readings) > 0:
                                # 2. calculate the value
                                # we take the median of all valid_readings weighted by the time of arrival, preferrring newer readings
                                readings = [r for (r,t) in valid_readings]
                                weights = [t for (r,t) in valid_readings]
                                import wquantiles # @Reimport  # zuban: ignore[no-redef]
                                probe2 = float(wquantiles.median(numpy.array(readings),numpy.array(weights))) # type:ignore[arg-type, unused-ignore] # pyright: ignore[reportArgumentType]
                                # 3. consume old readings
                                self.YOCTOvalues[1] = []
#                            if len(self.YOCTOvalues[1]) > 0:
##                                probe2 = numpy.average(self.YOCTOvalues[1])
#                                probe2 = numpy.median(self.YOCTOvalues[1])
#                                self.YOCTOvalues[1] = self.YOCTOvalues[1][-round((self.aw.qmc.delay/self.aw.qmc.YOCTO_dataRate)):]
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                            self.YOCTOvalues[1] = []
                        finally:
                            if self.YOCTOsemaphores[1].available() < 1:
                                self.YOCTOsemaphores[1].release(1)
                        if len(self.YOCTOlastvalues)>1:
                            if probe2 == -1:
                                probe2 = self.YOCTOlastvalues[1]
                            else:
                                self.YOCTOlastvalues[1] = probe2
                    if probe2 == -1 and self.YOCTOchan2 and self.YOCTOchan2.isOnline():
                        probe2 = cast(float, self.YOCTOchan2.get_currentValue()) # pyrefly:ignore[redundant-cast]
                    if probe2 != -1:
                        # convert temperature scale
                        if self.aw.qmc.YOCTOchan2Unit == 'C' and self.aw.qmc.mode == 'F':
                            probe2 = fromCtoFstrict(probe2)
                        elif self.aw.qmc.YOCTOchan2Unit == 'F' and self.aw.qmc.mode == 'C':
                            probe2 = fromFtoCstrict(probe2)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            elif mode == 1:
                try:
                    if self.aw.qmc.YOCTO_async[0]:
                        try:
                            #### lock shared resources #####
                            self.YOCTOsemaphores[0].acquire(1)
                            if len(self.YOCTOvalues[0]) > 0:
#                                probe1 = float(numpy.average(self.YOCTOvalues[0]))
                                probe1 = cast(float, numpy.median(self.YOCTOvalues[0])) # pyright: ignore[reportGeneralTypeIssues]
                                self.YOCTOvalues[0] = self.YOCTOvalues[0][-round(self.aw.qmc.delay/self.aw.qmc.YOCTO_dataRate):]
                        except Exception as e: # pylint: disable=broad-except
                            _log.exception(e)
                            self.YOCTOvalues[0] = []
                        finally:
                            if self.YOCTOsemaphores[0].available() < 1:
                                self.YOCTOsemaphores[0].release(1)
                        if probe1 == -1:
                            probe1 = self.YOCTOlastvalues[0]
                        else:
                            self.YOCTOlastvalues[0] = probe1
                    if probe1 == -1 and self.YOCTOsensor and self.YOCTOsensor.isOnline():
                        probe1 = cast(float, self.YOCTOsensor.get_currentValue())
                    if probe1 != -1:
                        # convert temperature scale
                        if self.aw.qmc.YOCTOchanUnit == 'C' and self.aw.qmc.mode == 'F':
                            probe1 = fromCtoFstrict(probe1)
                        elif self.aw.qmc.YOCTOchanUnit == 'F' and self.aw.qmc.mode == 'C':
                            probe1 = fromFtoCstrict(probe1)
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            elif mode == 5:
                try:
                    from yoctopuce.yocto_power import YPower  # zuban: ignore[no-redef]
                    if self.YOCTOchan1 and self.YOCTOchan1.isOnline() and isinstance(self.YOCTOchan1, YPower):
                        probe1 = cast(float, self.YOCTOchan1.get_currentValue())  # pyrefly:ignore[redundant-cast]
                        probe2 = cast(float, self.YOCTOchan1.get_meter())  # pyrefly:ignore[redundant-cast]
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            elif mode == 6:
                try:
                    from yoctopuce.yocto_power import YPower  # zuban: ignore[no-redef]
                    if self.YOCTOchan1 and self.YOCTOchan1.isOnline() and isinstance(self.YOCTOchan1, YPower):
                        probe1 = cast(float, self.YOCTOchan1.get_deliveredEnergyMeter())  # pyrefly:ignore[redundant-cast]
                        probe2 = cast(float, self.YOCTOchan1.get_receivedEnergyMeter())  # pyrefly:ignore[redundant-cast]
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            elif mode in {4, 7, 8, 9}:
                try:
                    if self.YOCTOchan1 and self.YOCTOchan1.isOnline():
                        probe1 = cast(float, self.YOCTOchan1.get_currentValue())  # pyrefly:ignore[redundant-cast]
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
                try:
                    if self.YOCTOchan2 and self.YOCTOchan2.isOnline():
                        probe2 = cast(float, self.YOCTOchan2.get_currentValue())  # pyrefly:ignore[redundant-cast]
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            # apply the emissivity to the IR value
            if mode == 2 and probe1 != -1 and probe2 != -1:
                probe2 = self.IRtemp(self.aw.qmc.YOCTO_emissivity, probe2, probe1)
            return probe1, probe2
        except Exception as ex: # pylint: disable=broad-except
            _log.exception(ex)
            try:
                if self.YOCTOthread is not None:
                    self.YOCTOthread.join()
                    self.YOCTOthread = None
                self.YOCTOsensor = None
                self.YOCTOchan1 = None
                self.YOCTOchan2 = None
                self.YOCTOtempIRavg = None
                self.YOCTOvalues = [[],[]]
                self.YOCTOlastvalues = [-1.0]*2
                YAPI.FreeAPI()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' YOCTOtemperatures() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1

    # if chan is given, it is expected to be a string <s> send along the "CHAN;<s>" command on each call
    # (not sending the unit or filter commands afterwards) and overwriting the self.arduinoETChannel and self.arduinoBTChannel settings
    def ARDUINOTC4temperature(self, chan:str|None = None) -> tuple[float, float]:
        t1:float = -1.
        t2:float = -1.
        res:list[str] = []
        command = ''
        try:
            #### lock shared resources #####
            self.COMsemaphore.acquire(1)
            result = ''
            if not self.SP.is_open:
                self.openport()
                #libtime.sleep(1)
                #Reinitialize Arduino in case communication was interrupted
                self.ArduinoIsInitialized = 0
            if self.SP.is_open:
                #INITIALIZE (ONLY ONCE)
                if not self.ArduinoIsInitialized or chan is not None:
                    self.SP.reset_input_buffer()
                    self.SP.reset_output_buffer()
                    #build initialization command
                    if chan is None:
                        et_channel = self.arduinoETChannel
                        if et_channel == 'None':
                            et_channel = '0'
                        bt_channel = self.arduinoBTChannel
                        if bt_channel == 'None':
                            bt_channel = '0'
                        #If extra device +ArduinoTC4_XX present. read all 4 Ts
                        if 28 in self.aw.qmc.extradevices: # +ArduinoTC4_34
                            vals = ['1','2','3','4']
                            try:
                                if self.arduinoETChannel and self.arduinoETChannel != 'None' and self.arduinoETChannel in vals:
                                    vals.pop(vals.index(self.arduinoETChannel))
                                if self.arduinoBTChannel and self.arduinoBTChannel != 'None' and self.arduinoBTChannel in vals:
                                    vals.pop(vals.index(self.arduinoBTChannel))
                            except Exception: # pylint: disable=broad-except
                                pass
                            command = 'CHAN;' + et_channel + bt_channel + vals[0] + vals[1]
                        else:
                        #no extra device +ArduinoTC4_XX present. reads ambient T, ET, BT
                            command = 'CHAN;' + et_channel + bt_channel + '00'
                    else:
                        command = f'CHAN;{chan}'
                        self.ArduinoIsInitialized = 1
                    #libtime.sleep(0.3)
                    self.SP.write(str2cmd(command + '\n'))       #send command
                    self.SP.flush()
                    libtime.sleep(.1)
                    result = ''
                    try:
                        result = self.SP.readline().decode('utf-8')[:-2]  #read
                    except Exception: # pylint: disable=broad-except
                        pass
                    if (not len(result) == 0 and not result.startswith('#')):
                        raise Exception(QApplication.translate('Error Message','Arduino could not set channels')) # pylint: disable=broad-exception-raised

                    if self.aw.seriallogflag:
                        settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                        self.aw.addserial('ArduinoTC4: ' + settings + ' || Tx = ' + command + ' || Rx = ' + result)

                    if result.startswith('#') and chan is None:
                        #OK. NOW SET UNITS
                        self.SP.reset_input_buffer()
                        self.SP.reset_output_buffer()
                        command = 'UNITS;' + self.aw.qmc.mode + '\n'   #Set units
                        self.SP.write(str2cmd(command))
                        self.SP.flush()
                        libtime.sleep(.1)
                        result = self.SP.readline().decode('utf-8')[:-2]
                        if (not len(result) == 0 and not result.startswith('#')):
                            raise Exception(QApplication.translate('Error Message','Arduino could not set temperature unit')) # pylint: disable=broad-exception-raised
                        #OK. NOW SET FILTER
                        self.SP.reset_input_buffer()
                        self.SP.reset_output_buffer()
#                        filt =  ','.join(map(str,self.aw.ser.ArduinoFILT))
                        filt =  ','.join([str(f) for f in self.aw.ser.ArduinoFILT])
                        command = 'FILT;' + filt + '\n'   #Set filters
                        self.SP.write(str2cmd(command))
                        result = self.SP.readline().decode('utf-8')[:-2]
                        if (not len(result) == 0 and not result.startswith('#')):
                            raise Exception(QApplication.translate('Error Message','Arduino could not set filters')) # pylint: disable=broad-exception-raised
                        ### EVERYTHING OK  ###
                        self.ArduinoIsInitialized = 1
                        self.aw.sendmessage(QApplication.translate('Message','TC4 initialized'))
                #READ TEMPERATURE
                command = 'READ\n'  #Read command.
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                self.SP.write(str2cmd(command))
                self.SP.flush()
                libtime.sleep(.1)
                rl = self.SP.readline().decode('utf-8', 'ignore')[:-2]
                res = [('-1' if el.strip() == '' else el) for el in rl.rsplit(',')]

                if self.aw.seriallogflag:
                    self.aw.addserial('ArduinoTC4: Tx = ' + str(command) + ' || Rx = ' + rl)
#                _log.debug("command: %s",command)
#                _log.debug("res: %s",res)

                #response: list ["t0","t1","t2"]  with t0 = internal temp; t1 = ET; t2 = BT on "CHAN;1200"
                #response: list ["t0","t1","t2","t3","t4"]  with t0 = internal temp; t1 = ET; t2 = BT, t3 = chan3, t4 = chan4 on "CHAN;1234" if ArduinoTC4_34 is configured
                # after PID_ON: + [,"Heater", "Fan", "SV"]
                if self.arduinoETChannel == 'None':
                    t1 = -1
                else:
                    try:
                        t1 = float(res[1])
                    except Exception: # pylint: disable=broad-except
                        t1 = -1
                if self.arduinoBTChannel == 'None':
                    t2 = -1
                else:
                    try:
                        t2 = float(res[2])
                    except Exception: # pylint: disable=broad-except
                        t2 = -1
                #if extra device +ArduinoTC4_34
                if chan is None and 28 in self.aw.qmc.extradevices:
                    #set the other values to extra temp variables
                    try:
                        self.aw.qmc.extraArduinoT1 = float(res[3])
                        self.aw.qmc.extraArduinoT2 = float(res[4])
                    except Exception: # pylint: disable=broad-except
                        self.aw.qmc.extraArduinoT1 = 0
                        self.aw.qmc.extraArduinoT2 = 0
                    if 32 in self.aw.qmc.extradevices: # +ArduinoTC4_56
                        try:
                            self.aw.qmc.extraArduinoT3 = float(res[5])
                            self.aw.qmc.extraArduinoT4 = float(res[6])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT3 = 0
                            self.aw.qmc.extraArduinoT4 = 0
                    if 44 in self.aw.qmc.extradevices: # +ArduinoTC4_78
                        # report SV as extraArduinoT5
                        try:
                            self.aw.qmc.extraArduinoT5 = float(res[7])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT5 = 0
                        # report Ambient Temperature as extraArduinoT6
                        try:
                            self.aw.qmc.extraArduinoT6 = float(res[0])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT6 = 0
                else:
                    if chan is None or len(res)<5:
                        self.aw.qmc.extraArduinoT1 = -1.
                        self.aw.qmc.extraArduinoT2 = -1.
                    else:
                        try:
                            self.aw.qmc.extraArduinoT1 = float(res[3])
                            self.aw.qmc.extraArduinoT2 = float(res[4])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT1 = 0
                            self.aw.qmc.extraArduinoT2 = 0
                    if 32 in self.aw.qmc.extradevices: # +ArduinoTC4_56
                        try:
                            self.aw.qmc.extraArduinoT3 = float(res[3])
                            self.aw.qmc.extraArduinoT4 = float(res[4])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT3 = 0
                            self.aw.qmc.extraArduinoT4 = 0
                    else:
                        self.aw.qmc.extraArduinoT3 = -1.
                        self.aw.qmc.extraArduinoT4 = -1.
                    if 44 in self.aw.qmc.extradevices or 117 in self.aw.qmc.extradevices: # +ArduinoTC4_78 or +HB AT
                        # report SV as extraArduinoT5
                        try:
                            self.aw.qmc.extraArduinoT5 = float(res[5])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT5 = 0
                        # report Ambient Temperature as extraArduinoT6
                        try:
                            self.aw.qmc.extraArduinoT6 = float(res[0])
                        except Exception: # pylint: disable=broad-except
                            self.aw.qmc.extraArduinoT6 = 0
                # overwrite temps by AT internal Ambient Temperature
                if self.aw.ser.arduinoATChannel != 'None':
                    if self.aw.ser.arduinoATChannel == 'T1':
                        t1 = float(res[0])
                    elif self.aw.ser.arduinoATChannel == 'T2':
                        t2 = float(res[0])
                    elif (28 in self.aw.qmc.extradevices or (32 in self.aw.qmc.extradevices and 28 not in self.aw.qmc.extradevices)) and self.aw.ser.arduinoATChannel == 'T3':
                        self.aw.qmc.extraArduinoT1 = float(res[0])
                    elif (28 in self.aw.qmc.extradevices or (32 in self.aw.qmc.extradevices and 28 not in self.aw.qmc.extradevices)) and self.aw.ser.arduinoATChannel == 'T4':
                        self.aw.qmc.extraArduinoT2 = float(res[0])
                    elif (28 in self.aw.qmc.extradevices and 32 in self.aw.qmc.extradevices) and self.aw.ser.arduinoATChannel == 'T5':
                        self.aw.qmc.extraArduinoT3 = float(res[0])
                    elif (28 in self.aw.qmc.extradevices and 32 in self.aw.qmc.extradevices) and self.aw.ser.arduinoATChannel == 'T6':
                        self.aw.qmc.extraArduinoT4 = float(res[0])
                if chan is not None:
                    if ((len(res)==4 and res[3] == 'F') or (len(res)==6 and res[5] == 'F')) and self.aw.qmc.mode != 'F':
                        # data is given in F, we convert it back to C
                        t1 = fromFtoCstrict(t1)
                        t2 = fromFtoCstrict(t2)
                        self.aw.qmc.extraArduinoT1 = fromFtoCstrict(self.aw.qmc.extraArduinoT1)
                        self.aw.qmc.extraArduinoT2 = fromFtoCstrict(self.aw.qmc.extraArduinoT2)
                        self.aw.qmc.extraArduinoT6 = fromFtoCstrict(self.aw.qmc.extraArduinoT6)
                    elif ((len(res)==4 and res[3] != 'F') or (len(res)==6 and res[5] != 'F')) and self.aw.qmc.mode == 'F':
                        # data is given in C, we convert it back to F
                        t1 = fromCtoFstrict(t1)
                        t2 = fromCtoFstrict(t2)
                        self.aw.qmc.extraArduinoT1 = fromCtoFstrict(self.aw.qmc.extraArduinoT1)
                        self.aw.qmc.extraArduinoT2 = fromCtoFstrict(self.aw.qmc.extraArduinoT2)
                        self.aw.qmc.extraArduinoT6 = fromCtoFstrict(self.aw.qmc.extraArduinoT6)
            return t1, t2
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
            # self.closeport() # closing the port on error is to serve as the Arduino needs time to restart and has to be reinitialized!
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message', 'Exception:') + ' ser.ARDUINOTC4temperature(): {0}').format(str(e)),(exc_tb.tb_lineno if exc_tb is not None else 0))
            return -1.,-1.
        finally:
            if self.COMsemaphore.available() < 1:
                self.COMsemaphore.release(1)
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial(f'ArduinoTC4: {settings} || Tx = {command} || Rx = {res} || Ts= {t1:.2f}, {t2:.2f}, {self.aw.qmc.extraArduinoT1:.2f}, {self.aw.qmc.extraArduinoT2:.2f}, {self.aw.qmc.extraArduinoT3:.2f}, {self.aw.qmc.extraArduinoT4:.2f}')


    @staticmethod
    def TEVA18Bconvert(seg:int) -> int:
        if seg == 0x7D:
            return 0
        if seg == 0x05:
            return 1
        if seg == 0x5B:
            return 2
        if seg == 0x1F:
            return 3
        if seg == 0x27:
            return 4
        if seg == 0x3E:
            return 5
        if seg == 0x7E:
            return 6
        if seg == 0x15:
            return 7
        if seg == 0x7F:
            return 8
        if seg == 0x3F:
            return 9
        return -1

    def TEVA18Btemperature(self) -> tuple[float, float]:
        import binascii
        r = b''
        fReturn:float = 0
        try:
            run = 1
            counter = 0
            while run:

                seg1:int|None = None
                seg2:int|None = None
                seg3:int|None = None
                seg4:int|None = None

                #MaWa
                #really interesting:
                #need this sleep. without artisan hangs after 20 to 40 seconds.
                #seems like iam running the loop forever, forever .... with sleep it is ok
                #seen this sometimes in communication between threads in C or C++. --> volatile problem?
                if counter > 0:
                    libtime.sleep(0.7)
                counter = counter + 1
                if not self.SP.is_open:
                    self.openport()
                    libtime.sleep(1)
                if self.SP.is_open:
                    self.SP.reset_input_buffer() # self.SP.flushInput() # deprecated in v3
                    r = self.SP.read(14)
                    if len(r) != 14:
                        continue
#                    s200 = binascii.hexlify(r[0].to_bytes(1,'big'))
                    s201 = binascii.hexlify(r[1].to_bytes(1,'big'))
                    s202 = binascii.hexlify(r[2].to_bytes(1,'big'))
                    s203 = binascii.hexlify(r[3].to_bytes(1,'big'))
                    s204 = binascii.hexlify(r[4].to_bytes(1,'big'))
                    s205 = binascii.hexlify(r[5].to_bytes(1,'big'))
                    s206 = binascii.hexlify(r[6].to_bytes(1,'big'))
                    s207 = binascii.hexlify(r[7].to_bytes(1,'big'))
                    s208 = binascii.hexlify(r[8].to_bytes(1,'big'))
    #                s209 = binascii.hexlify(r[9].to_bytes(1,'big'))
    #                s210 = binascii.hexlify(r[10].to_bytes(1,'big'))
    #                s211 = binascii.hexlify(r[11].to_bytes(1,'big'))
    #                s212 = binascii.hexlify(r[12].to_bytes(1,'big'))
                    s213 = binascii.hexlify(r[13].to_bytes(1,'big'))
#                   t200 = int(s200,16)
                    t201 = int(s201,16)
                    t202 = int(s202,16)
                    t203 = int(s203,16)
                    t204 = int(s204,16)
                    t205 = int(s205,16)
                    t206 = int(s206,16)
                    t207 = int(s207,16)
                    t208 = int(s208,16)
    #                t209 = int(s209,16)
    #                t210 = int(s210,16)
    #                t211 = int(s211,16)
    #                t212 = int(s212,16)
                    t213 = int(s213,16)
                    # is meter in temp mode?
                    # first check byte order
                    if ((t213 & 0xf0) >> 4) != 14:
                        #ERROR try again .....
                        continue
#                    elif ((t213 & 0x0f) & 0x02) != 2:
#                        #ERROR
#                        # device seems not to be in temp mode, break here
#                        raise ValueError
                    # convert
                    bNegative = 0
                    iDivisor:float = 0
                    # first lets check the byte order
                    # seg1 bytes
                    if ((t201 & 0xf0) >> 4) == 2 and ((t202 & 0xf0) >> 4) == 3:
                        seg1 = ((t201 & 0x0f) << 4) + (t202 & 0x0f)
                    else:
                        continue
                    # seg2 bytes
                    if ((t203 & 0xf0) >> 4) == 4 and ((t204 & 0xf0) >> 4) == 5:
                        seg2 = ((t203 & 0x0f) << 4) + (t204 & 0x0f)
                    else:
                        continue
                    # seg3 bytes
                    if ((t205 & 0xf0) >> 4) == 6 and ((t206 & 0xf0) >> 4) == 7:
                        seg3 = ((t205 & 0x0f) << 4) + (t206 & 0x0f)
                    else:
                        continue
                    # seg4 bytes
                    if ((t207 & 0xf0) >> 4) == 8 and ((t208 & 0xf0) >> 4) == 9:
                        seg4 = ((t207 & 0x0f) << 4) + (t208 & 0x0f)
                    else:
                        continue
                    # is negative?
                    if seg1 & 0x80:
                        bNegative = 1
                        seg1 = seg1 & ~0x80
                    # check divisor
                    if seg2 & 0x80:
                        iDivisor = 1000.
                        seg2 = seg2 & ~0x80
                    elif seg3 & 0x80:
                        iDivisor = 100.
                        seg3 = seg3 & ~0x80
                    elif seg4 & 0x80:
                        iDivisor = 10.
                        seg4 = seg4 & ~0x80
                    iValue = 0
                    fReturn = 0
                    i = self.TEVA18Bconvert(seg1)
                    if i < 0:
                        # recv nonsense, try again
                        continue
                    iValue = i * 1000
                    i = self.TEVA18Bconvert(seg2)
                    if i < 0:
                        # recv nonsense, try again
                        continue
                    iValue = iValue + (i * 100)
                    i = self.TEVA18Bconvert(seg3)
                    if i < 0:
                        # recv nonsense, try again
                        continue
                    iValue = iValue + (i * 10)
                    i = self.TEVA18Bconvert(seg4)
                    if i < 0:
                        # recv nonsense, try again
                        continue
                    iValue = iValue + i
                    # what about the divisor?
                    if iDivisor > 0:
                        fReturn = iValue / iDivisor
                    # is value negative?
                    if fReturn and bNegative:
                        fReturn = fReturn * (-1)
                    #ok seems we got valid value
                    # break loop here
                    run = 0
            #Since the meter reads only one temperature, send 0 as ET and fReturn as BT
            if fReturn:
                return 0.,fReturn    #  **** RETURN T HERE  ******
            raise ValueError
        except ValueError:
            #self.closeport()
            error = QApplication.translate('Error Message','Value Error:') + ' ser.TEVA18Btemperature()'
            timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror(timez + ' ' + error,getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1
        except Exception as ex:  # pylint: disable=broad-except
            _log.exception(ex)
            #self.closeport()
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.TEVA18Btemperature() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return -1,-1
        finally:
            #note: logged chars should not be binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('TEVA18B: ' + settings + ' || Tx = ' + 'No command' + ' || Rx = ' + cmd2str(binascii.hexlify(r)))

    def HHM28multimeter(self) -> tuple[str, str]:
        # This meter sends a continuous frame byte by byte. It only transmits data. It does not receive commands.
        # A frame is composed of 14 ordered bytes. A byte is represented below enclosed in "XX"
        # FRAME  = ["1A","2B","3C","4D","5E","6F","7G","8H","9I","10J","11K","12L","13M","14N"]
        # The first 4 bits of each byte are dedicated to identify the byte in the frame by using a number.
        # The last 4 bits of each byte are dedicated to carry Data. Depending on the byte number, the meaning of data changes.
        # Bytes 2,3,4,5,6,7,8,9 carry data bits that represent actual segments of the four LCD numbers of the meter display.
        # Bytes 1,10,11,12,13 carry data bits that represent other symbols like F (for Farad), u (for micro), M (for Mega), etc, of the meter display
        frame = b''
        r, r2 = b'', b''
        i = 0
        dec = 0
        try:
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer() # self.SP.flushInput() # deprecated in v3
                self.SP.reset_output_buffer() # self.SP.flushOutput() # deprecated in v3
            #keep reading till the first byte of next frame (till we read an actual 1 in 1A )
            for _ in range(28):  #any number > 14 will be OK
                r = self.SP.read(1)
                if r:
                    fb = (r[0] & 0xf0) >> 4
                    if fb == 1:
                        r2 = self.SP.read(13)   #read the remaining 13 bytes to get 14 bytes
                        break
                else:
                    raise ValueError('No Data received')
##                if (r[0] & 0xf0) >> 4 == 1:
##                    r2 = self.SP.read(13)   #read the remaining 13 bytes to get 14 bytes
##                    break
            frame = r + r2
            #check bytes
            for i in range(14):
                number = fb = (frame[i] & 0xf0) >> 4
                if number != i+1:
                    #find device index
                    raise ValueError('Data corruption')
            if len(frame) == 14:
                #extract data from frame in to a list containing the hex string values of the data
                data:list[str] = []
                for i in range(14):
                    data.append(hex(frame[i] & 0x0f)[2:])
                #The four LCD digits are BC + DE + FG + HI
                digits:list[str] = [data[1]+data[2],data[3]+data[4],data[5]+data[6],data[7]+data[8]]
                #find sign
                sign = ''   # +
                if (int(digits[0],16) & 0x80) >> 7:
                    sign = '-'
                #find location of decimal point
                for i in range(4):
                    if (int(digits[i],16) & 0x80) >> 7:
                        dec = i
                        digits[i] = hex(int(digits[i],16) & 0x7f)[2:]  #remove decimal point
                        if len(digits[i]) < 2:
                            digits[i] = '0' + digits[i]
                #find value from table
                table = {'00':' ','68':'L','7d':'0','05':'1','5b':'2','1f':'3',
                         '27':'4','3e':'5','7e':'6','15':'7','7f':'8','3f':'9'}
                val = ''
                #some errors found in values: "38","5d",0A,etc
                for i in range(4):
                    if digits[i] in table:
                        val += table[digits[i]]
                    else:
                        raise ValueError('Data corruption')
                number_str = '.'.join((val[:dec],val[dec:]))  #add the decimal point
                #find symbols
                tablesymbols = [
                                ['AC','','',''],    #["AC","","Auto","RS232"]
                                ['u','n','k','diode'],
                                ['m','%','M','Beep'],
                                ['F','Ohm','Relative','Hold'],
                                ['A','V','Hz','Low Batt']
                                ]
                masks:list[int] = [0x08,0x04,0x02,0x01]
                nbytes:list[int] = [0,9,10,11,12]
                symbols:str = ''
                for p in range(5):
                    for i in range(4):
                        if int(data[nbytes[p]],16) & masks[i]:
                            symbols += ' ' + tablesymbols[p][i]
                return (sign + number_str), symbols
            raise ValueError(f'Needed 14 bytes but only received {len(frame)}')
        except ValueError:
            #self.closeport()
            error  = QApplication.translate('Error Message','Value Error:') + ' ser.HHM28multimeter()'
            timez = QDateTime.currentDateTime().toString('hh:mm:ss.zzz')    #zzz = milliseconds
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror(timez + ' ' + error,getattr(exc_tb, 'tb_lineno', '?'))
            #find device index
            if self.aw.qmc.device == 23:
                if len(self.aw.qmc.temp1):
                    return str(self.aw.qmc.temp1[-1]),str(self.aw.qmc.temp2[-1])
                return '0','0'
            index = self.aw.qmc.extradevices.index(23)
            if len(self.aw.qmc.extratemp1[i]):
                return str(self.aw.qmc.extratemp1[index][-1]),str(self.aw.qmc.temp2[-1])
            return '0','0'
        except Exception as ex:  # pylint: disable=broad-except
            _log.exception(ex)
            #self.closeport()
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.HHM28multimeter() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
            return '0', '0'
        finally:
            #note: logged chars should not be binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial('HHM28multimeter: ' + settings + ' || Tx = ' + 'No command' + ' || Rx = ' + str(frame))

    #sends a command to the ET/BT device. (used by eventaction to send serial command to e.g. Arduino)
    def sendTXcommand(self, command:bytes|str) -> None:
        try:
            #### lock shared resources #####
            self.aw.qmc.samplingSemaphore.acquire(1)
            if not self.SP.is_open:
                self.openport()
            if self.SP.is_open:
                self.SP.reset_input_buffer()
                self.SP.reset_output_buffer()
                if isinstance(command, str):
                    if self.aw.qmc.device == 19 and not command.endswith('\n'):
                        command += '\n'
                    self.SP.write(str2cmd(command))
                elif isinstance(command, bytes):
                    self.SP.write(command)
                #self.SP.flush()
        except Exception as ex:  # pylint: disable=broad-except
            _log.exception(ex)
            #self.closeport() # do not close the serial port as reopening might take too long
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror((QApplication.translate('Error Message','Exception:') + ' ser.sendTXcommand() {0}').format(str(ex)),getattr(exc_tb, 'tb_lineno', '?'))
        finally:
            if self.aw.qmc.samplingSemaphore.available() < 1:
                self.aw.qmc.samplingSemaphore.release(1)
            #note: logged chars should not be binary
            if self.aw.seriallogflag:
                settings = self.comport + ',' + str(self.baudrate) + ',' + str(self.bytesize)+ ',' + self.parity + ',' + str(self.stopbits) + ',' + str(self.timeout)
                self.aw.addserial(f'Serial Command: {settings} || Tx = {command!r} || Rx = No answer needed')



#########################################################################
#############  Extra Serial Ports #######################################
#########################################################################

class extraserialport:

    __slots__ = ['aw', 'comport', 'baudrate', 'bytesize', 'parity', 'stopbits', 'timeout', 'devicefunctionlist', 'device', 'SP']

    def __init__(self, aw:'ApplicationWindow') -> None:
        self.aw = aw

        #default initial settings. They are changed by settingsload() at initiation of program according to the device chosen
        self.comport:str = '/dev/cu.usbserial-FTFKDA5O'      #NOTE: this string should not be translated.
        self.baudrate:int = 19200
        self.bytesize:int = 8
        self.parity:str= 'N'
        self.stopbits:int = 1
        self.timeout:float = 0.4
        self.devicefunctionlist:dict[str, Callable[[], tuple[float,float,float]]|None] = {}
        self.device:str|None = None
        self.SP:serial.Serial|None = None

    def confport(self) -> None:
        if self.SP is not None:
            self.SP.port = self.comport
            self.SP.baudrate = self.baudrate
            self.SP.bytesize = self.bytesize
            self.SP.parity = self.parity
            self.SP.stopbits = self.stopbits
            self.SP.timeout = self.timeout
            if platform.system() != 'Windows':
                self.SP.exclusive = True

    def openport(self) -> None:
        try:
            self.confport()
            #open port
            if self.SP is not None and not self.SP.is_open:
                self.SP.open()
        except Exception:  # pylint: disable=broad-except
            if self.SP is not None:
                self.SP.close()
            error = QApplication.translate('Error Message','Serial Exception:')
            _, _, exc_tb = sys.exc_info()
            self.aw.qmc.adderror(error + ' Unable to open serial port',getattr(exc_tb, 'tb_lineno', '?'))

    def closeport(self) -> None:
        if self.SP is not None:
            self.SP.close()

    # this one is called from scale and color meter code
    def connect(self,error:bool=True) -> bool:
        if self.SP is None:
            try:
                import serial  # @UnusedImport
                self.SP = serial.Serial()
            except Exception as e:  # pylint: disable=broad-except
                if error:
                    _, _, exc_tb = sys.exc_info()
                    self.aw.qmc.adderror((QApplication.translate('Error Message','Serial Exception:') + ' connect() {0}').format(str(e)),getattr(exc_tb, 'tb_lineno', '?'))
        if self.SP is not None:
            try:
                self.openport()
                return self.SP.is_open
            except Exception as e:  # pylint: disable=broad-except
                if error:
                    _, _, exc_tb = sys.exc_info()
                    self.aw.qmc.adderror((QApplication.translate('Error Message','Serial Exception:') + ' connect() {0}').format(str(e)),getattr(exc_tb, 'tb_lineno', '?'))
                return False
        else:
            return False
