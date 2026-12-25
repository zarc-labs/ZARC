# SPDX-License-Identifier: Apache-2.0
import shutil
import socket
import subprocess
import time
import unittest
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.simulation.communication_console import observations
from engineering.simulation.communication_mqtt import exchange, mqtt_dependency


class MQTTTests(unittest.TestCase):
    def test_port_validation(self):
        for port in (0, -1, 65536, True, '1883'):
            with self.assertRaises(ValueError):
                exchange(port)

    def test_real_broker_exchange(self):
        binary = shutil.which('mosquitto')
        if binary is None:
            self.skipTest('optional local Mosquitto executable unavailable')
        try:
            mqtt_dependency()
        except (PackageNotFoundError, RuntimeError):
            self.skipTest('optional pinned Paho dependency unavailable')
        # Only the selected local broker release is admitted for this fixture.
        info = subprocess.run([binary, '-h'], capture_output=True, timeout=5)
        if b'mosquitto version 2.0.22\n' not in info.stdout + info.stderr:
            self.skipTest('selected Mosquitto 2.0.22 fixture version unavailable')
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / 'broker.conf'
            config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
            process = subprocess.Popen([binary, '-c', str(config)], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            try:
                # TIMING-DEPENDENT: startup of the external Mosquitto fixture process.
                # The loop is condition-driven (it breaks the moment the reserved port
                # accepts), so the sleep is only the re-check interval, never a wait.
                deadline = time.monotonic() + 5
                while True:
                    if process.poll() is not None or time.monotonic() > deadline:
                        self.fail('isolated broker did not start')
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.05)
                self.assertIsNone(process.poll())
                result = exchange(port)
                self.assertEqual(result['observations'], list(observations()))
                self.assertEqual(result['qos'], 1)
                self.assertEqual(result['acceptance'], 'NOT RUN')
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

if __name__ == "__main__":
    unittest.main()
