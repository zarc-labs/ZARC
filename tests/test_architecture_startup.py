"""Architecture-first startup regression checks (not a real WebGL test)."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

# The published home route loads website/lab.js as <script type="module"> and lab.js imports the
# vendored ES-module build of three.js, so the startup contract can only be exercised the same way:
# as a module graph. This harness rebuilds the published layout in a throwaway directory - lab.js
# beside a vendor/ holding the two bundles it loads - and answers the same question the classic-script
# version of this test asked: when the browser cannot provide a WebGL context, must the hero leave its
# "Loading 3D architecture..." state and say the model is unavailable, and it must never be left on
# the exterior view. It is still not a WebGL test; nothing renders.
NODE_HARNESS = """
import assert from 'node:assert/strict';
const nodes={};
const mk=(name,extra={})=>{const n={id:name,hidden:true,dataset:{},style:{},textContent:'',
  addEventListener(){},removeEventListener(){},setAttribute(){},getAttribute:()=>null,
  querySelector:()=>null,querySelectorAll:()=>[],focus(){},...extra};nodes[name]=n;return n;};
const root=mk('vehicle-scene');
const canvas=mk('vehicle-canvas',{getContext:()=>null,width:0,height:0});
mk('vehicle-viewport'); mk('lab-hotspots'); mk('lab-overlay');
mk('model-controls'); mk('component-controls'); mk('lab-selected'); mk('component-info');
const strong={},paragraph={};
// The published markup has no R35 poster (the model is excluded from the tree), so those ids stay null.
mk('lab-fallback'); nodes['lab-fallback']={hidden:false,querySelector:s=>s==='strong'?strong:paragraph};
const warnings=[];
const realWarn=console.warn.bind(console);
console.warn=(...args)=>{warnings.push(args.join(' '));realWarn(...args);};
globalThis.window=globalThis;
globalThis.document={getElementById:id=>nodes[id]||null,querySelector:()=>null,querySelectorAll:()=>[],
  createElementNS:()=>mk('generated',{getContext:()=>null,style:{}}),createElement:()=>mk('generated',{}),
  addEventListener(){},removeEventListener(){},hidden:false,
  documentElement:{style:{}},body:{style:{}}};
globalThis.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){}});
globalThis.requestAnimationFrame=()=>0; globalThis.cancelAnimationFrame=()=>{};
await import('./lab.mjs');
assert.equal(root.dataset.renderer,'unavailable');
assert.equal(nodes['lab-fallback'].hidden,false);
assert.equal(canvas.hidden,true);
assert.equal(strong.textContent,'3D architecture unavailable');
assert.match(paragraph.textContent,/architecture and profile explorer/);
// The load path must not carry the UMD deprecation notice this page used to print on every visit.
assert.deepEqual(warnings.filter(text=>/deprecated with r150/.test(text)),[],
  'the module load printed the UMD deprecation notice');
// lab.js binds the namespace for the lazily imported loader, so that contract is checked here too.
assert.equal(globalThis.window.THREE.REVISION,'160');
assert.ok(globalThis.window.THREE.WebGLRenderer);
"""


class ArchitectureStartupTests(unittest.TestCase):
    def test_architecture_default_and_navigation(self):
        markup = (ROOT / "src/website/overview.py").read_text(encoding="utf-8")
        renderer = (ROOT / "website/lab.js").read_text(encoding="utf-8")
        self.assertIn('data-lab-mode="architecture" aria-pressed="true"', markup)
        self.assertIn("Loading 3D architecture", markup)
        self.assertIn('href="engineering-studio.html"', markup)
        self.assertNotIn('setR35View("exterior");', renderer)
        self.assertIn('setR35View("architecture");', renderer)

    def test_home_route_loads_the_vendor_bundle_as_a_module_only(self):
        """The portal's three.js arrives through lab.js, never through a second script tag.

        A `<script defer src="vendor/three.min.js">` tag here is how every visitor got the UMD
        build's own deprecation console.warn, so the tag is refused by name as well as by effect.
        """
        markup = (ROOT / "src/website/overview.py").read_text(encoding="utf-8")
        self.assertIn('<script type="module" src="lab.js">', markup)
        self.assertNotIn('src="vendor/three.min.js"', markup)

    @unittest.skipUnless(shutil.which("node"), "Node.js not provisioned")
    def test_missing_renderer_ends_loading_without_exterior(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            (stage / "vendor").mkdir()
            shutil.copyfile(ROOT / "website/lab.js", stage / "lab.mjs")
            for name in ("three.module.min.js", "gltf-loader.min.js"):
                shutil.copyfile(ROOT / "website/vendor" / name, stage / "vendor" / name)
            (stage / "check.mjs").write_text(NODE_HARNESS, encoding="utf-8", newline="\n")
            result = subprocess.run(["node", "check.mjs"], cwd=stage, capture_output=True,
                                    text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
