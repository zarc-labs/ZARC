"""Browser harness lifecycle regression checks without a site build."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import subprocess
import unittest

from engineering.tooling.publication.verify_experience_browser import HARNESS, SCRIPT


NODE_FIXTURE = r"""
const vm = require("node:vm");
const fs = require("node:fs");
const result = {textContent: "PENDING"};
const button = {disabled: false, click() {}};
const poster = {hidden: false, dataset: {model: "never.glb"},
                querySelector() {return {naturalWidth: 1};}};
const nodes = {"r35-poster": poster, "r35-load": button,
               "r35-status": {textContent: "Fixture loader refused"},
               "vehicle-canvas": {hidden: true}};
const page = {URL: "about:blank", getElementById(id) {return nodes[id];},
              querySelector(selector) {return nodes[selector.slice(1)];}};
class Observer {
  constructor(callback) {this.callback = callback;}
  observe() {}
  disconnect() {}
}
let load;
const frame = {
  dataset: {src: "index.html"},
  contentDocument: page,
  contentWindow: {URL, location: {href: "http://localhost/index.html"},
                  performance: {getEntriesByName() {return [];}},
                  MutationObserver: Observer, setTimeout, clearTimeout},
  addEventListener(event, callback) {
    if (event !== "load") throw new Error("unexpected event");
    load = callback;
    // An initial empty iframe load must not start the assertions.
    callback();
  },
  set src(value) {
    if (value !== "index.html" || !load) throw new Error("navigation before listener");
    page.URL = "http://localhost/index.html";
    load();
  }
};
const document = {getElementById(id) {return id === "site" ? frame : result;}};
vm.runInNewContext(fs.readFileSync(0, "utf8"), {document});
setImmediate(() => {
  if (result.textContent !== "FAIL: Fixture loader refused") {
    console.error(result.textContent);
    process.exitCode = 1;
  }
});
"""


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
        # Execute the real harness script against a minimal Node DOM double.
        # The separate required full-site smoke test uses Chromium.
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node not installed")
        completed = subprocess.run([node, "-e", NODE_FIXTURE], input=SCRIPT,
                                   text=True, capture_output=True, timeout=10)
        self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == "__main__":
    unittest.main()
