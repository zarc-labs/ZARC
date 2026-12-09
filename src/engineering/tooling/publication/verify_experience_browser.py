"""Headless browser smoke test for the public experience; no runtime dependency."""
from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
from threading import Thread

HARNESS = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Experience smoke test</title></head><body><pre id="result">PENDING</pre><iframe id="site" data-src="index.html" width="1150" height="850" title="Site under test"></iframe><script src="experience-smoke-test.js"></script></body></html>"""
SCRIPT = """
"use strict";
const frame = document.getElementById("site");
const result = document.getElementById("result");
let started = false;
frame.addEventListener("load", async () => {
  // The initial empty iframe can load before navigation to the test page.
  if (started || !frame.contentDocument || frame.contentDocument.URL === "about:blank") return;
  started = true;
  result.textContent = "RUNNING: page loaded";
  try {
    const d = frame.contentDocument, w = frame.contentWindow;
    const $ = id => d.getElementById(id);
    const check = (condition, label) => {if (!condition) throw new Error(label);};
    const click = selector => {const node=d.querySelector(selector);check(node,selector);node.click();};
    const pressed = selector => d.querySelector(selector).getAttribute("aria-pressed")==="true";
    const set = (id,value) => {$(id).value=value;$(id).dispatchEvent(new w.Event("input",{bubbles:true}));};
    const poster=$("r35-poster");
    if(poster){
      const modelUrl=new w.URL(poster.dataset.model,w.location.href).href;
      const modelRequests=()=>w.performance.getEntriesByName(modelUrl).length;
      check(!poster.hidden&&$("vehicle-canvas").hidden,"Poster-first exterior");
      check(poster.querySelector("img").naturalWidth>0,"Studio poster loaded");
      check(modelRequests()===0,"No GLB request before activation");
      result.textContent="RUNNING: exterior model load";
      await new Promise((resolve,reject)=>{
        const button=$("r35-load");
        let timer, finished=false;
        const finish=error=>{
          if(finished)return;
          finished=true;
          observer.disconnect();
          w.clearTimeout(timer);
          if(error)reject(error);else resolve();
        };
        const inspect=()=>{
          if(poster.hidden)finish();
          else if(!button.disabled)finish(new Error($("r35-status").textContent||"Exterior loader stopped without displaying model"));
        };
        // Observe before activation; also check immediate completion or refusal.
        const observer=new w.MutationObserver(inspect);
        observer.observe(poster,{subtree:true,attributes:true,attributeFilter:["hidden","disabled"]});
        timer=w.setTimeout(()=>finish(new Error("Exterior load timed out")),45000);
        try{click("#r35-load");inspect();}catch(error){finish(error);}
      });
      check(modelRequests()===1,"Exterior loaded on demand");
      check($("lab-view-label").textContent==="GT-R R35 EXTERIOR","Loaded exterior view");
      click('[data-view="front"]');click('[data-view="rear"]');click('[data-view="reset"]');
      click('#r35-views [data-r35-view="architecture"]');
      check($("vehicle-scene").dataset.r35View==="architecture","Architecture view");
      click('#r35-views [data-r35-view="exterior"]');
      check(poster.hidden&&modelRequests()===1,"Exterior reused");
      click('#r35-views [data-r35-view="architecture"]');
    }
    result.textContent="RUNNING: vehicle and interaction checks";
    check(!$("vehicle-canvas").hidden,"Canvas enhancement");
    check($("vehicle-canvas").width>0,"Canvas rendered");
    check($("vehicle-scene").dataset.renderer==="webgl","Actual WebGL renderer");
    check(Number($("vehicle-scene").dataset.triangles)>10000,"Detailed 3D geometry");
    check(Number($("vehicle-scene").dataset.visibleRoutes)>0,"Visible communication routes");
    check($("lab-fallback").hidden,"Single visible vehicle");
    check(!d.querySelector("#vehicle-viewport svg"),"No duplicate SVG vehicle");
    check(d.querySelectorAll("[data-bus]").length===5,"Communication filters");
    const beforeRoutes=Number($("vehicle-scene").dataset.visibleRoutes);
    click('[data-bus="can"]');check(!pressed('[data-bus="can"]'),"CAN filter");
    check(Number($("vehicle-scene").dataset.visibleRoutes)<beforeRoutes,"CAN routes hidden");
    click('[data-bus="can"]');
    click('[data-lab-mode="flow"]');check($("vehicle-scene").dataset.labMode==="flow","Data flow mode");
    click('[data-lab-mode="architecture"]');
    check(!$("model-controls").hidden,"Model controls");
    click('[data-view="left"]');click('[data-view="zoom-in"]');
    if(!poster){
      click('[data-view="cutaway"]');check(!pressed('[data-view="cutaway"]'),"Cutaway toggles");
      check(Number($("vehicle-scene").dataset.visibleRoutes)===0,"Exterior hides internal routes");
      click('[data-view="reset"]');check(pressed('[data-view="cutaway"]'),"Reset");
    }
    click('[data-topology-button="central"]');check($("vehicle-scene").dataset.topology==="central","Central topology");
    click("#zarc-toggle");check($("vehicle-scene").dataset.zarc==="off","Optional overlay");
    click('[data-profile-filter="2"]');check(d.querySelectorAll("[data-profile-group]:not([hidden])").length===1,"Profile filter");
    click('[data-profile-filter="all"]');check(d.querySelectorAll(".profile").length===21,"All profiles");
    const profile=d.querySelector(".profile");profile.querySelector("summary").click();check(profile.open,"Profile details");
    click('[data-adoption="exchange"]');check($("adoption-label").textContent==="Offline exchange","Adoption selection");
    set("baseline-cost",1000000);set("reduction",30);set("adoption-cost",100000);
    check($("net-percent").textContent==="20.0% of baseline","Positive scenario");
    check(Math.abs(Number($("wf-gross").getAttribute("height"))-45)<1e-6,"Waterfall gross height");
    set("reduction",0);check($("net-percent").textContent==="-10.0% of baseline","Negative scenario");
    check(Number($("wf-gross").getAttribute("height"))===0,"Zero gross");
    set("baseline-cost",0);check($("net-percent").textContent==="No positive baseline","Zero baseline");
    check(Math.abs(Number($("wf-net").getAttribute("height"))-150)<1e-6,"Zero baseline adoption cost");
    // Mutations update the component controls asynchronously; allow layout and observer delivery.
    w.setTimeout(()=>{
      try{
        const hpc=Array.from($("component-controls").children).find(b=>b.textContent==="HPC");
        check(hpc,"Central component buttons");hpc.click();
        check($("component-info").textContent.includes("advisory"),"Component boundary");
        check($("lab-zarc-state").textContent.includes("ZARC OFF"),"Optional overlay visual state");
        frame.width=390;
        w.setTimeout(()=>{
          try{
            check(d.documentElement.scrollWidth<=d.documentElement.clientWidth+2,"Mobile width");
            result.textContent="PASS: vehicle, profiles, adoption, waterfall and mobile layout";
          }catch(error){result.textContent="FAIL: "+error.message;}
        },100);
      }catch(error){result.textContent="FAIL: "+error.message;}
    },100);
  }catch(error){result.textContent="FAIL: "+error.message;}
});
// Register the listener before starting navigation; do not rely on catching
// an iframe load that may already have completed while the script was fetched.
frame.src = frame.dataset.src;
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    root = args.site.resolve()
    chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                   if (path := shutil.which(name))), None)
    if not chrome:
        raise SystemExit("Browser smoke test requires Chrome or Chromium")
    harness = root / "experience-smoke-test.html"
    script = root / "experience-smoke-test.js"
    if harness.exists() or script.exists():
        raise SystemExit("Browser smoke test harness path already exists")
    harness.write_text(HARNESS, encoding="utf-8")
    script.write_text(SCRIPT, encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        completed = subprocess.run(
            [chrome, "--headless", "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
             "--disable-dev-shm-usage", "--virtual-time-budget=60000",
             "--window-size=1280,950", "--dump-dom",
             f"http://127.0.0.1:{server.server_port}/{harness.name}"],
            text=True, capture_output=True, timeout=90, check=True,
        )
        expected = '<pre id="result">PASS: vehicle, profiles, adoption, waterfall and mobile layout</pre>'
        if expected not in completed.stdout:
            raise SystemExit("Browser smoke test failed:\n" + completed.stdout[-2500:] + "\n" + completed.stderr[-1500:])
        print("PASS: vehicle, profiles, adoption, waterfall and mobile layout")
        if args.screenshots:
            args.screenshots.mkdir(parents=True, exist_ok=True)
            for label, dimensions in (("desktop", "1440,1120"), ("mobile", "390,1000")):
                destination = args.screenshots.resolve() / f"{label}.png"
                subprocess.run([chrome, "--headless", "--no-sandbox", "--use-gl=angle",
                                "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                "--disable-dev-shm-usage", "--force-prefers-reduced-motion",
                                "--virtual-time-budget=3000", f"--window-size={dimensions}",
                                f"--screenshot={destination}",
                                f"http://127.0.0.1:{server.server_port}/index.html"],
                               check=True, capture_output=True, timeout=90)
                if not destination.is_file() or destination.stat().st_size < 1000:
                    raise SystemExit(f"Screenshot was not generated: {label}")
    finally:
        server.shutdown()
        server.server_close()
        harness.unlink(missing_ok=True)
        script.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
