# Each check runs in a fresh interpreter (other test modules replace modules in sys.modules).
# A small script stands in for the Swift Bluetooth helper.
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = Path(__file__).resolve().parents[3]

# stands in for sfbluetooth: says it is connected, records what it is sent, sends one temperature
FAKE_HELPER = '''#!{python}
import os, sys
log = os.environ['FAKE_LOG']
def note(text):
    with open(log, 'a') as f:
        f.write(text + '\\n')
note('start ' + sys.argv[1])
os.write(1, b'#ready\\r')
os.write(1, b'02038\\r')
if os.environ.get('FAKE_MODE') == 'drop':
    sys.exit(2)
buffer = b''
while chunk := os.read(0, 64):
    buffer += chunk
    while b'\\r' in buffer:
        frame, buffer = buffer.split(b'\\r', 1)
        note('got ' + frame.decode())
note('closed')
'''

PRELUDE = '''
import os, sys, time
from pathlib import Path
from artisanlib import sonofresco
from artisanlib.sonofresco import Sonofresco, bluetooth_name
sonofresco.find_helper = lambda: os.environ['FAKE_HELPER']
Sonofresco.HANDSHAKE_DELAY = 0.1
Sonofresco.POLL_INTERVAL = 0.1
log = Path(os.environ['FAKE_LOG'])
def lines():
    return log.read_text().splitlines() if log.exists() else []
def wait_for(predicate, seconds=10.0):
    end = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < end, lines()
        time.sleep(0.05)
def device():
    return Sonofresco({'port': '/dev/cu.Roaster-12oz', 'baudrate': 9600, 'bytesize': 8,
        'stopbits': 1, 'parity': 'N', 'timeout': 1.0, 'clear_HUPCL': False})
'''


def run(code:str, tmp_path:Path, **env:str) -> None:
    helper = tmp_path / 'helper'
    helper.write_text(FAKE_HELPER.format(python=sys.executable))
    helper.chmod(0o755)
    environment = dict(os.environ, PYTHONPATH=str(SRC), FAKE_HELPER=str(helper), FAKE_LOG=str(tmp_path / 'log'), **env)
    result = subprocess.run([sys.executable, '-c', PRELUDE + textwrap.dedent(code)], cwd=SRC, env=environment,
        capture_output=True, text=True, timeout=90, check=False)
    assert result.returncode == 0, result.stderr


def test_only_roaster_ports_go_over_bluetooth(tmp_path:Path) -> None:
    run('''
        assert bluetooth_name('/dev/cu.Roaster-12oz') == 'Roaster-12oz'
        assert bluetooth_name('/dev/cu.Roaster-1kg') == 'Roaster-1kg'
        assert bluetooth_name('/dev/cu.usbserial-10') is None
        assert bluetooth_name('COM4') is None
        sonofresco.find_helper = lambda: None
        assert bluetooth_name('/dev/cu.Roaster-12oz') is None
    ''', tmp_path)


def test_reads_and_polls_through_the_helper(tmp_path:Path) -> None:
    run('''
        dev = device(); dev.start()
        wait_for(lambda: dev.getBT() == 38)
        wait_for(lambda: 'got 01' in lines())
        assert lines()[:2] == ['start Roaster-12oz', 'got 00'], lines()
        dev.stop()
        wait_for(lambda: 'closed' in lines())   # the helper is told to close the link, not killed
    ''', tmp_path)


def test_reconnects_when_the_link_drops(tmp_path:Path) -> None:
    run('''
        dev = device(); dev.start()
        wait_for(lambda: lines().count('start Roaster-12oz') >= 2, 20)
        dev.stop()
    ''', tmp_path, FAKE_MODE='drop')


def test_reconnects_when_the_link_goes_silent(tmp_path:Path) -> None:
    run('''
        Sonofresco.SILENCE_LIMIT = 0.5
        dev = device(); dev.start()
        wait_for(lambda: lines().count('start Roaster-12oz') >= 2, 20)
        dev.stop()
    ''', tmp_path)
