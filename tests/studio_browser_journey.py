# SPDX-License-Identifier: MIT
"""Exercise real Studio browser controls on a locally generated portal."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
from threading import Thread
import sys

HARNESS = """<!doctype html><meta charset="utf-8"><pre id="result">PENDING</pre>
<iframe id="site" title="Studio" width="1000" height="800"></iframe>
<script>
const frame=document.getElementById('site'), result=document.getElementById('result');
frame.onload=()=>{
  const d=frame.contentDocument;
  if(!d||d.URL==='about:blank')return;
  const $=id=>d.getElementById(id);
  const check=(v,m)=>{if(!v)throw Error(m)};
  try{
    check(!$('workspace-export').disabled,'initial valid workspace');
    $('workspace-id').value='test-gateway';
    $('workspace-add').click();
    check(JSON.parse($('workspace-ecus').value).some(e=>e.id==='test-gateway'),'add ECU');
    check(!$('workspace-inventory').hidden,'visible topology inventory');
    check($('workspace-inventory-rows').textContent.includes('test-gateway'),'inventory reflects added ECU');
    $('workspace-event-ecu').value='test-gateway';
    $('workspace-event-ecu').dispatchEvent(new frame.contentWindow.Event('change',{bubbles:true}));
    $('workspace-port-name').value='temperature';
    $('workspace-port-kind').value='adc';
    $('workspace-port-add').click();
    check(JSON.parse($('workspace-ecus').value).find(e=>e.id==='test-gateway').peripherals.temperature==='adc','guided peripheral allocated');
    $('workspace-event-port').value='temperature';
    $('workspace-event-port').dispatchEvent(new frame.contentWindow.Event('change',{bubbles:true}));
    check($('workspace-event-value').max==='65535','ADC value range');
    $('workspace-event-tick').value='2';
    $('workspace-event-value').value='1';
    $('workspace-event-add').click();
    check(JSON.parse($('workspace-events').value).some(e=>e.ecu==='test-gateway'&&e.tick===2),'guided stimulus added');
    check($('workspace-port-remove').disabled,'dependent peripheral removal refused');
    const remove=$('workspace-event-rows').querySelector('[aria-label="Remove stimulus 2"]');
    check(!!remove,'guided stimulus removal available');
    remove.click();
    check(!JSON.parse($('workspace-events').value).some(e=>e.ecu==='test-gateway'),'guided stimulus removed');
    check(!$('workspace-port-remove').disabled,'unreferenced peripheral removable');
    $('workspace-port-remove').click();
    check(!Object.hasOwn(JSON.parse($('workspace-ecus').value).find(e=>e.id==='test-gateway').peripherals,'temperature'),'peripheral removed');
    $('workspace-view-mode').value='native';
    $('workspace-view-mode').dispatchEvent(new frame.contentWindow.Event('change',{bubbles:true}));
    check($('workspace-event-add').disabled&&$('workspace-event-list').hidden,'native stimulus editor disabled');
    check($('workspace-port-add').disabled&&$('workspace-port-remove').disabled,'native peripheral editor disabled');
    check($('workspace-inventory-rows').textContent.includes('Network'),'native network inventory');
    $('workspace-view-mode').value='functional';
    $('workspace-view-mode').dispatchEvent(new frame.contentWindow.Event('change',{bubbles:true}));
    $('workspace-save').click();
    $('workspace-new').click();
    check(!JSON.parse($('workspace-ecus').value).some(e=>e.id==='test-gateway'),'reset workspace');
    $('workspace-restore').click();
    check(JSON.parse($('workspace-ecus').value).some(e=>e.id==='test-gateway'),'restore workspace');
    $('workspace-clear').click();
    $('workspace-events').value='invalid';
    $('workspace-events').dispatchEvent(new frame.contentWindow.Event('input',{bubbles:true}));
    check($('workspace-export').disabled,'invalid workspace refused');
    check($('workspace-inventory').hidden&&$('workspace-event-list').hidden,'stale inventory and stimuli cleared');
    $('workspace-new').click();
    check(!$('workspace-export').disabled,'recover valid workspace');
    result.textContent='PASS: Studio authoring controls';
  }catch(e){result.textContent='FAIL: '+e.message;}
};
frame.src='engineering-studio.html';
</script>"""


def main(root):
    root=Path(root).resolve()
    chrome=next((p for n in ("google-chrome","chromium","chromium-browser") if (p:=shutil.which(n))),None)
    if not chrome or not (root/"engineering-studio.html").is_file():
        raise ValueError("Generated portal and Chrome/Chromium required")
    harness=root/"studio-browser-test.html"
    with harness.open("x",encoding="utf-8") as file:
        file.write(HARNESS)
    server=None
    try:
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=root))
        Thread(target=server.serve_forever,daemon=True).start()
        run=subprocess.run([chrome,"--headless","--disable-dev-shm-usage","--virtual-time-budget=15000",
            "--dump-dom",f"http://127.0.0.1:{server.server_port}/{harness.name}"],
            capture_output=True,text=True,timeout=60,check=True)
        if '<pre id="result">PASS: Studio authoring controls</pre>' not in run.stdout:
            raise RuntimeError(run.stdout[-3000:]+"\n"+run.stderr[-1000:])
        print("PASS: Studio authoring controls")
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        harness.unlink()


if __name__=="__main__":
    main(sys.argv[1])
