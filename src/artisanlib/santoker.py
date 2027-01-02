#
# ABOUT
# Santoker Network support for artisan scope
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

__lazy_modules__ = { 'asyncio', 'pymodbus.framer.rtu' }

import asyncio
import logging

from pymodbus.framer import FramerRTU # pyright:ignore[reportPrivateImportUsage]
from collections.abc import Callable
from typing import override, Final, TYPE_CHECKING

if TYPE_CHECKING:
    from artisanlib.atypes import SerialSettings # pylint: disable=unused-import
    from bleak.backends.characteristic import BleakGATTCharacteristic  # pylint: disable=unused-import

from artisanlib.async_comm import AsyncComm, AsyncIterable, IteratorReader, FrameExtractor, NEED_MORE, BAD
from artisanlib.ble_port import ClientBLE

_log: Final[logging.Logger] = logging.getLogger(__name__)

class SantokerCube_BLE(ClientBLE):

    # Santoker Cube (RFstar) service and characteristics UUIDs
    SANTOKER_CUBE_NAME:Final[str] = 'SANTOKER'
    SANTOKER_CUBE_SERVICE_UUID:Final[str] = '6e400001-b5a3-f393-e0a9-e50e24dcca9e' # Nordic UART Service # advertised service UUID
    SANTOKER_CUBE_NOTIFY_UUID:Final[str] = '6e400003-b5a3-f393-e0a9-e50e24dcca9e'
    SANTOKER_CUBE_WRTIE_UUID:Final[str] = '6e400002-b5a3-f393-e0a9-e50e24dcca9e'

    MAX_QUEUE_SIZE:Final[int] = 50 # max read buffer (number of payloads not bytes!)
    QUEUE_PUT_TIMEOUT:Final[float] = 0.01 # read buffer put timeout on full queue in seconds

    def __init__(self,
                    frame_extractor:FrameExtractor,
                    handle_frame:Callable[[bytes],None],
                    idle_timeout:float = 0.5,
                    connected_handler:Callable[[], None]|None = None,
                    disconnected_handler:Callable[[], None]|None = None):
        super().__init__()

        # Protocol parser variables
        self._read_queue : asyncio.Queue[bytes]|None = None
        self._extractor: FrameExtractor = frame_extractor
        self._handle_frame = handle_frame
        self._idle_timeout: float = idle_timeout

        # handlers
        self._connected_handler = connected_handler
        self._disconnected_handler = disconnected_handler

        self.add_device_description(self.SANTOKER_CUBE_SERVICE_UUID, self.SANTOKER_CUBE_NAME)
        self.add_notify(self.SANTOKER_CUBE_NOTIFY_UUID, self.notify_callback)
        self.add_write(self.SANTOKER_CUBE_SERVICE_UUID, self.SANTOKER_CUBE_WRTIE_UUID)


    async def queue_put_timeout(self, data:bytes) -> None:
        try:
            # timeout queue.put which block on full queue to prevent stacking, as long as processing is faster than QUEUE_PUT_TIMEOUT
            if self._read_queue is not None:
                self._read_queue.put_nowait(data)
        except Exception as e: # pylint: disable=broad-except
            _log.error(e)

    def notify_callback(self, _sender:'BleakGATTCharacteristic', data:bytearray) -> None:
        if hasattr(self, '_async_loop_thread') and self._async_loop_thread is not None and self._read_queue is not None:
            if self._logging:
                _log.debug('notify: %s => %s', self._read_queue.qsize(), data)
            asyncio.run_coroutine_threadsafe(
                self.queue_put_timeout(bytes(data)),
                self._async_loop_thread.loop)

    @override
    def on_connect(self) -> None: # pylint: disable=no-self-use
        if self._connected_handler is not None:
            try:
                self._connected_handler()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    @override
    def on_disconnect(self) -> None: # pylint: disable=no-self-use
        if self._disconnected_handler is not None:
            try:
                self._disconnected_handler()
            except Exception as e: # pylint: disable=broad-except
                _log.exception(e)

    async def reader(self) -> None:
        self._read_queue = asyncio.Queue(maxsize=self.MAX_QUEUE_SIZE) # queue needs to be started in the current async event loop!
        stream = IteratorReader(AsyncIterable(self._read_queue))
        while True:
            try:
                if self._extractor.pending:
                    chunk = await asyncio.wait_for(stream.read(4096), self._idle_timeout)
                else:
                    chunk = await stream.read(4096)
                frames = self._extractor.feed(chunk) if chunk else []
            except TimeoutError:
                frames, chunk = self._extractor.resync(), b'x'   # stalled on a false header; not EOF
            if not chunk:
                return                                     # EOF => read task ends => reconnect
            for frame in frames:
                try:
                    self._handle_frame(frame)
                except Exception:  # pylint: disable=broad-except
                    _log.exception('error handling frame')  # a handler bug must not drop the link
            await asyncio.sleep(0)


    @override
    def on_start(self) -> None:
        if hasattr(self, '_async_loop_thread') and self._async_loop_thread is not None:
            # start the reader
            asyncio.run_coroutine_threadsafe(
                    self.reader(),
                    self._async_loop_thread.loop)



class Santoker(AsyncComm):

    HEADER_WIFI:Final[bytes] = b'\xEE\xA5'
    HEADER_BT:Final[bytes] = b'\xEE\xB5'
    CODE_HEADER:Final[bytes] = b'\x02\x04'
    TAIL:Final[bytes] = b'\xff\xfc\xff\xff'
    FRAME_OVERHEAD:Final[int] = 12   # header(2)+target(1)+code(2)+len(1)+crc(2)+tail(4)

    # data targets
    BOARD:Final[bytes] = b'\xF0'
    LEGACY_BT:Final[bytes] = b'\xF1'
    LEGACY_ET:Final[bytes] = b'\xF2'
    BT:Final[bytes] = b'\xF3'
    ET:Final[bytes] = b'\xF4'
    BT_ROR:Final[bytes] = b'\xF5'
    ET_ROR:Final[bytes] = b'\xF6'
    IR:Final[bytes] = b'\xF8'
    POWER:Final[bytes] = b'\xFA'
    AIR:Final[bytes] = b'\xCA'
    DRUM:Final[bytes] = b'\xC0'
    #
    CHARGE:Final = b'\x80'
    DRY:Final = b'\x81'
    FCs:Final = b'\x82'
    SCs:Final = b'\x83'
    DROP:Final = b'\x84'
    #
    # unsupported commands:
    MIN_POWER = b'\x85'
    MAX_POWER = b'\x86'
    BT_CALIB = b'\x87'
    ET_CALIB = b'\x88'

    __slots__ = [ 'HEADER', '_charge_handler', '_dry_handler', '_fcs_handler', '_scs_handler', '_drop_handler', '_board',
                    '_legacy_bt', '_legacy_et', '_bt', '_et', '_bt_ror', '_et_ror', '_ir',
                    '_power', '_air', '_drum', '_CHARGE', '_DRY', '_FCs', '_SCs', '_DROP', '_connect_using_ble', '_ble_client' ]

    def __init__(self, host:str = '127.0.0.1', port:int = 8080, serial:'SerialSettings|None' = None,
                connect_using_ble:bool = False,
                connected_handler:Callable[[], None]|None = None,
                disconnected_handler:Callable[[], None]|None = None,
                charge_handler:Callable[[], None]|None = None,
                dry_handler:Callable[[], None]|None = None,
                fcs_handler:Callable[[], None]|None = None,
                scs_handler:Callable[[], None]|None = None,
                drop_handler:Callable[[], None]|None = None) -> None:

        super().__init__(host, port, serial, connected_handler, disconnected_handler)

        self.HEADER:bytes = (self.HEADER_BT if connect_using_ble else self.HEADER_WIFI)

        self._connect_using_ble:bool = connect_using_ble

        # handlers
        self._charge_handler:Callable[[], None]|None = charge_handler
        self._dry_handler:Callable[[], None]|None = dry_handler
        self._fcs_handler:Callable[[], None]|None = fcs_handler
        self._scs_handler:Callable[[], None]|None = scs_handler
        self._drop_handler:Callable[[], None]|None = drop_handler

        # current readings
        self._board:float = -1  # board temperature in °C
        self._legacy_bt:float = -1 # legacy bean temperature in °C
        self._legacy_et:float = -1 # legacy environmental temperature in °C
        self._bt:float = -1     # bean temperature in °C
        self._et:float = -1     # environmental temperature in °C
        self._bt_ror:float = -1 # bean temperature rate-of-rise in C°/min
        self._et_ror:float = -1 # environmental temperature rate-of-rise in C°/min
        self._ir:float = -1     # IR temperature in °C
        self._power:int = -1    # heater power in % [0-100]
        self._air:int = -1      # fan speed in % [0-100]
        self._drum:int = -1     # drum speed in % [0-100]

        # current roast state
        self._CHARGE:bool = False
        self._DRY:bool = False
        self._FCs:bool = False
        self._SCs:bool = False
        self._DROP:bool = False

        self._ble_client:SantokerCube_BLE|None = \
                (SantokerCube_BLE(FrameExtractor((self.HEADER_BT, self.HEADER_WIFI), self.probe_frame), self.handle_frame, 0.5, connected_handler, disconnected_handler) if
                    self._connect_using_ble else None)


    # external API to access machine state

    def getBoard(self) -> float:
        return self._board
    def getBT(self) -> float:
        return self._bt
    def getET(self) -> float:
        return self._et
    def getBT_RoR(self) -> float:
        return self._bt_ror
    def getET_RoR(self) -> float:
        return self._et_ror
    def getIR(self) -> float:
        return self._ir
    def getPower(self) -> int:
        return self._power
    def getAir(self) -> int:
        return self._air
    def getDrum(self) -> int:
        return self._drum
    def getBTlegacy(self) -> float:
        return self._legacy_bt
    def getETlegacy(self) -> float:
        return self._legacy_et

    def resetReadings(self) -> None:
        self._board = -1
        self._bt = -1
        self._et = -1
        self._bt_ror = -1
        self._et_ror = -1
        self._ir = -1
        self._power = -1
        self._air = -1
        self._drum = -1

    # message decoder

    def register_reading(self, target:bytes, data:bytes) -> None:
        value:int
        # convert data into the integer data
        if target in {self.BT_ROR, self.ET_ROR}:
            # first for bits of the RoR data contain the sign of the value
            if len(data) != 2:
                return
            unsigned_data = bytearray(data)
            unsigned_data[0] = data[0] & 15 # clear first 4 bits
            value = int.from_bytes(bytes(unsigned_data), 'big')
            if data[0] & 240 != 176: # first 4 bits not a positive sign (b1011)
                value = - value
        else:
            value = int.from_bytes(data, 'big')
#        if self._logging:
#            _log.debug('register_reading(%s,%s)',target,value)
        if target == self.BOARD:
            self._board = value / 10.0
        elif target == self.LEGACY_BT:
            legacy_BT = value / 10.0
            self._legacy_bt = (legacy_BT if self._legacy_bt == -1 else (2*legacy_BT + self._legacy_bt)/3)
            if self._logging:
                _log.debug('legacy BT: %s',self._legacy_bt)
        elif target == self.LEGACY_ET:
            legacy_ET = value / 10.0
            self._legacy_et = (legacy_ET if self._legacy_et == -1 else (2*legacy_ET + self._legacy_et)/3)
            if self._logging:
                _log.debug('legacy ET: %s',self._legacy_et)
        elif target == self.BT:
            BT = value / 10.0
            self._bt = (BT if self._bt == -1 else (2*BT + self._bt)/3)
            if self._logging:
                _log.debug('BT: %s',self._bt)
        elif target == self.ET:
            ET = value / 10.0
            self._et = (ET if self._et == -1 else (2*ET + self._et)/3)
            if self._logging:
                _log.debug('ET: %s',self._et)
        elif target == self.BT_ROR:
            self._bt_ror = value / 10.0
        elif target == self.ET_ROR:
            self._et_ror = value / 10.0
        elif target == self.IR:
            IR = value / 10.0
            self._ir = (IR if self._ir == -1 else (2*IR + self._ir)/3)
        elif target == self.POWER:
            self._power = value
        elif target == self.AIR:
            self._air = value
        elif target == self.DRUM:
            self._drum = value
        #
        elif target == self.CHARGE:
            b = bool(value)
            if b and b != self._CHARGE and self._charge_handler is not None:
                try:
                    self._charge_handler()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            self._CHARGE = b
        elif target == self.DRY:
            b = bool(value)
            if b and b != self._DRY and self._dry_handler is not None:
                try:
                    self._dry_handler()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            self._DRY = b
        elif target == self.FCs:
            b = bool(value)
            if b and b != self._FCs and self._fcs_handler is not None:
                try:
                    self._fcs_handler()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            self._FCs = b
        elif target == self.SCs:
            b = bool(value)
            if b and b != self._SCs and self._scs_handler is not None:
                try:
                    self._scs_handler()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            self._SCs = b
        elif target == self.DROP:
            b = bool(value)
            if b and b != self._DROP and self._drop_handler is not None:
                try:
                    self._drop_handler()
                except Exception as e: # pylint: disable=broad-except
                    _log.exception(e)
            self._DROP = b
#        elif self._logging and target in {self.MIN_POWER, self.MAX_POWER, self.BT_CALIB, self.ET_CALIB}:
#            _log.debug('unsupported data target %s', target)
#        elif self._logging:
#            _log.debug('unknown data target %s', target)



    def probe_frame(self, buf: bytearray) -> int:
        """buf starts with a BT or WiFi header. Checks are ordered cheapest-first
        and as early as possible, so a false header is rejected without waiting."""
        n = len(buf)
        if n >= 5 and bytes(buf[3:5]) != self.CODE_HEADER:
            if self._logging:
                _log.debug('unexpected CODE_HEADER: %s', bytes(buf[3:5]))
            return BAD
        if n < 6:
            return NEED_MORE
        data_len = buf[5]
        total = data_len + self.FRAME_OVERHEAD
        if n < total:
            return NEED_MORE
        if bytes(buf[8 + data_len:total]) != self.TAIL:
            return BAD
        # the first CRC byte is often wrongly 0x00 on the wire, so only the second is checked
        calculated = FramerRTU.compute_CRC(bytes(buf[3:6 + data_len])) & 0xFF
        if buf[7 + data_len] != calculated:
            if self._logging:
                _log.debug('CRC error')
            return BAD
        return total

    @override
    def make_extractor(self) -> FrameExtractor|None:
        return None if self._connect_using_ble else FrameExtractor((self.HEADER_BT, self.HEADER_WIFI), self.probe_frame)

    @override
    def handle_frame(self, frame: bytes) -> None:
        # adopt the header the machine uses (BT or WiFi) for our outgoing messages
        self.HEADER = frame[:2]
        data_len = frame[5]
        self.register_reading(frame[2:3], frame[6:6 + data_len])


    # send message interface

    # message encoder for values as unsigned integers
    def create_msg(self, target:bytes, value: int) -> bytes:
        data_len = 3 #(value.bit_length() + 7) // 8
        data = self.CODE_HEADER + data_len.to_bytes(1, 'big') + value.to_bytes(data_len, 'big')
        crc: bytes = FramerRTU.compute_CRC(data).to_bytes(2, 'big')
        return self.HEADER + target + data + crc + self.TAIL

    def send_msg(self, target:bytes, value: int) -> None:
        if self._connect_using_ble and hasattr(self, '_ble_client') and self._ble_client is not None:
            # send via BLE
            if self._logging:
                _log.debug('send_msg(%s,%s): %s',target,value,self.create_msg(target, value))
            try:
                self._ble_client.send(self.create_msg(target, value))
            except TimeoutError:
                pass
        else:
            # send via socket
            self.send(self.create_msg(target, value))


    @override
    def start(self, connect_timeout:float=5) -> None:
        if self._connect_using_ble and hasattr(self, '_ble_client') and self._ble_client is not None:
            self._ble_client.setLogging(self._logging)
            self._ble_client.start(case_sensitive=False, scan_timeout=5, connect_timeout=connect_timeout)
        else:
            super().start(connect_timeout)

    @override
    def stop(self) -> None:
        if self._connect_using_ble and hasattr(self, '_ble_client') and self._ble_client is not None:
            self._ble_client.stop()
            #del self._ble_client # on this level the released object should be automatically collected by the GC
            self._ble_client = None
        else:
            super().stop()


def main() -> None:
    import time
    santoker = Santoker(host = '10.10.100.254', port = 20001)
    santoker.start()
    for _ in range(4):
        print('>>> hallo')
        santoker.send_msg(santoker.POWER,1000) # set power to 1000Hz
        time.sleep(1)
        print('BT',santoker.getBT())
        time.sleep(1)
    santoker.stop()
    time.sleep(1)
    #print('thread alive?',santoker._thread.is_alive())

if __name__ == '__main__':
    main()
