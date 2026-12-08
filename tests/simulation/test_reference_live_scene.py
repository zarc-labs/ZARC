# SPDX-License-Identifier: MIT
import unittest
from threading import Thread
from urllib.request import urlopen
from urllib.error import HTTPError
from xml.etree import ElementTree as ET
from engineering.simulation.reference_live_scene import project_scene
from engineering.simulation.reference_vehicle_demo import run_demo
from engineering.simulation.reference_studio import StudioRun, make_server


class LiveSceneTests(unittest.TestCase):
    def test_project_all_roles_and_observed_lamps(self):
        frames = run_demo()["record"]["graph_run"]["record"]["frames"]
        for f in frames:
            svg = project_scene(f)
            root = ET.fromstring(svg)
            self.assertEqual(len([n for n in root.iter() if "data-role" in n.attrib]), 21)
            self.assertEqual(len(root.findall("{*}polygon")), 90)
            o = f["outputs"]["observer"]
            self.assertEqual("#fff4b0" in svg, bool(o["lamp"]))
            self.assertEqual("#fb5757" in svg, bool(o["brake_lamp"]))
        self.assertNotEqual(project_scene(frames[0]),project_scene(frames[6]))

    def test_read_only_scene_endpoint(self):
        session = StudioRun()
        session._state = "RUNNING"
        session._observe(run_demo()["record"]["graph_run"]["record"]["frames"][0])
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base+"/scene/0",timeout=3) as r:
                self.assertEqual(r.headers.get_content_type(), "image/svg+xml")
                self.assertIn(b'data-role="sensor"', r.read())
            for path in ("/scene/1","/scene/-1","/scene/00000"):
                with self.assertRaises(HTTPError) as err:
                    urlopen(base+path,timeout=3)
                self.assertEqual(err.exception.code,404)
            with urlopen(base,timeout=3) as r:
                self.assertIn(b'id="scene3d"',r.read())
        finally:
            server.shutdown(); server.server_close(); thread.join()
