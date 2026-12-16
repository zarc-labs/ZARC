"""Architecture-first startup regression checks (not a real WebGL test)."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ArchitectureStartupTests(unittest.TestCase):
    def test_architecture_default_and_navigation(self):
        markup = (ROOT / "src/website/overview.py").read_text(encoding="utf-8")
        renderer = (ROOT / "website/lab.js").read_text(encoding="utf-8")
        self.assertIn('data-lab-mode="architecture" aria-pressed="true"', markup)
        self.assertIn("Loading 3D architecture", markup)
        self.assertIn('href="engineering-studio.html"', markup)
        self.assertNotIn('setR35View("exterior");', renderer)
        self.assertIn('setR35View("architecture");', renderer)

    @unittest.skipUnless(shutil.which("node"), "Node.js not provisioned")
    def test_missing_renderer_ends_loading_without_exterior(self):
        script = """
const assert = require('node:assert/strict');
const root={dataset:{}}, canvas={hidden:true}, strong={}, paragraph={};
const fallback={hidden:false,querySelector:s=>s==='strong'?strong:paragraph};
const nodes={'vehicle-scene':root,'vehicle-canvas':canvas,'lab-fallback':fallback};
global.window={};
global.document={getElementById:id=>nodes[id]||null};
require('./website/lab.js');
assert.equal(root.dataset.renderer,'unavailable');
assert.equal(fallback.hidden,false);
assert.equal(canvas.hidden,true);
assert.equal(strong.textContent,'3D architecture unavailable');
assert.match(paragraph.textContent,/architecture and profile explorer/);
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
