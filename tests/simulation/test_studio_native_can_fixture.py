# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch
from engineering.simulation import studio_native_can_fixture as fixture
from engineering.simulation.communication_socketcan import encode, FIXTURE_ID


class NativeFixtureTests(unittest.TestCase):
    def exchange(self, *, observer):
        rows=[]
        for i,(fd,payload) in enumerate(((False,b"ZARC"),(True,bytes(range(12))))):
            observer({"protocol":"canfd" if fd else "can","identifier":FIXTURE_ID,
                      "abi_hex":encode(payload,fd=fd).hex(),"payload_hex":payload.hex(),
                      "sequence":i,"scope":"DEDICATED_LINUX_VCAN_FIXTURE"})
            rows.append({"fd":fd,"payload_hex":payload.hex()})
        return {"observations":rows}

    def test_retention_and_incomplete_refusal(self):
        with patch.object(fixture,"exchange",side_effect=self.exchange):
            record=fixture.acquire_fixture()["record"]
        self.assertEqual(len(record["observations"]),2)
        self.assertEqual(record["ethernet"],"NOT RUN")
        with patch.object(fixture,"exchange",return_value={"observations":[]}):
            with self.assertRaises(ValueError):
                fixture.acquire_fixture()

if __name__ == "__main__":
    unittest.main()
