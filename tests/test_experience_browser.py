"""Browser harness lifecycle regression checks without a site build."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from tools.verify_experience_browser import HARNESS, SCRIPT


class BrowserHarnessTests(unittest.TestCase):
    def test_navigation_starts_after_listener(self):
        self.assertIn('data-src="index.html"', HARNESS)
        self.assertNotIn(' src="index.html"', HARNESS)
        self.assertLess(SCRIPT.index('frame.addEventListener("load"'),
                        SCRIPT.index("frame.src = frame.dataset.src"))
        self.assertIn('frame.contentDocument.URL === "about:blank"', SCRIPT)

    def test_observer_precedes_activation(self):
        self.assertLess(SCRIPT.index("observer.observe(poster"),
                        SCRIPT.index('click("#r35-load");inspect()'))
        self.assertIn("Exterior load timed out", SCRIPT)

    def test_immediate_loader_refusal_is_reported(self):
        # A tiny real browser fixture exercises the exact smoke script up to
        # model activation. It intentionally lacks a working model loader.
        browser = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                        if (path := shutil.which(name))), None)
        if browser is None:
            self.skipTest("Chrome/Chromium not installed; full smoke test requires it")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "experience-smoke-test.html").write_text(HARNESS, encoding="utf-8")
            (root / "experience-smoke-test.js").write_text(SCRIPT, encoding="utf-8")
            # A local 1x1 SVG image makes naturalWidth positive, without
            # accessing a remote resource or the production model.
            (root / "poster.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>',
                encoding="utf-8")
            (root / "index.html").write_text(
                '<!doctype html><div id="r35-poster" data-model="never.glb">'
                '<img src="poster.svg"><button id="r35-load">Load</button>'
                '<span id="r35-status">Fixture loader refused</span></div>'
                '<canvas id="vehicle-canvas" hidden></canvas>',
                encoding="utf-8")
            server = ThreadingHTTPServer(("127.0.0.1", 0),
                                         partial(SimpleHTTPRequestHandler, directory=root))
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                completed = subprocess.run(
                    [browser, "--headless", "--no-sandbox", "--disable-dev-shm-usage",
                     "--virtual-time-budget=10000", "--dump-dom",
                     f"http://127.0.0.1:{server.server_port}/experience-smoke-test.html"],
                    text=True, capture_output=True, timeout=30, check=True)
                self.assertIn('id="result">FAIL: Fixture loader refused</pre>', completed.stdout)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
