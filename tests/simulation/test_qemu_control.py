"""Local protocol contract tests; no claim that a native QEMU ran."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from engineering.simulation.qemu_control import available, change


@unittest.skipUnless(available(), "requires local Unix sockets")
class QmpContractTests(unittest.TestCase):
    def exchange(self, operation, before, after, reject=False):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "monitor.sock"
            seen = []
            errors = []
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
                server.bind(str(path))
                server.listen(1)
                server.settimeout(3)

                def serve():
                    try:
                        connection, _ = server.accept()
                        with connection, connection.makefile("rwb") as stream:
                            connection.settimeout(3)

                            def send(value):
                                stream.write(json.dumps(value).encode() + b"\n")
                                stream.flush()

                            send({"QMP": {"version": {}, "capabilities": []}})
                            for i in range(4):
                                request = json.loads(stream.readline())
                                name = request["execute"]
                                seen.append(name)
                                if reject and name in ("stop", "cont"):
                                    send({"error": {"class": "GenericError"}, "id": request["id"]})
                                    return
                                if name == "query-status":
                                    state = before if i == 1 else after
                                    result = {"status": state, "running": state == "running"}
                                else:
                                    result = {}
                                if name in ("stop", "cont"):
                                    send({"event": "STOP" if name == "stop" else "RESUME"})
                                send({"return": result, "id": request["id"]})
                    except Exception as exc:
                        errors.append(exc)

                worker = Thread(target=serve)
                worker.start()
                try:
                    if reject or after == before:
                        with self.assertRaises(ValueError):
                            change(path, operation)
                    else:
                        self.assertEqual(change(path, operation),
                                         "PAUSED" if operation == "pause" else "RUNNING")
                finally:
                    worker.join(4)
                self.assertFalse(worker.is_alive())
                self.assertEqual(errors, [])
                self.assertEqual(seen[:3], ["qmp_capabilities", "query-status",
                                           "stop" if operation == "pause" else "cont"])

    def test_stop_requires_acknowledged_paused_state(self):
        self.exchange("pause", "running", "paused")
        self.exchange("pause", "running", "running")
        self.exchange("pause", "running", "running", reject=True)

    def test_resume_from_prelaunch(self):
        self.exchange("resume", "prelaunch", "running")


if __name__ == "__main__":
    unittest.main()
