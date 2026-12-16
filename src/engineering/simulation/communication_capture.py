# SPDX-License-Identifier: Apache-2.0
"""Read-only completed-capture projection with explicit clock and source boundaries."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from .provider import ROLES, VARIANTS, RenodeArtifactProvider

RESOURCE = '/api/v1/capture'


def capture_report(root, variant):
    if type(variant) is not str or variant not in VARIANTS:
        raise ValueError('unsupported fixture variant')
    provider = RenodeArtifactProvider()
    root = Path(root)
    record = provider.observe(root, variant)
    # Reject a changed capture rather than joining different file generations.
    if provider.observe(root, variant) != record:
        raise ValueError('capture changed during validation')
    result = {'schema': 'zarc.communication-capture/1',
              'source': 'CALLER_SUPPLIED_RECORDED_CAPTURE',
              'provider': record['provider'], 'variant': variant,
              'environment': 'SIL_CAPTURE_FORMAT', 'freshness': 'HISTORICAL',
              'cross_clock_order': 'NOT ASSERTED', 'raw_network_frames': 'UNAVAILABLE',
              'native_execution_here': 'NOT RUN', 'acceptance': 'NOT RUN',
              'nodes': {}}
    for role in ROLES:
        node = record['nodes'][role]
        result['nodes'][role] = {'capture_sha256': node['sha256'],
                                 'clock_domain': role + '.device-uptime',
                                 'markers': node['markers'], 'observations': node['events']}
    return {'report': result, 'sha256': sha256_object(result)}


PAGE = b'''<!doctype html><html lang="en"><meta charset="utf-8"><title>ZARC capture communication</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
body{font:16px system-ui;max-width:70rem;margin:2rem auto;padding:0 1rem}pre{white-space:pre-wrap;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{padding:.5rem;border-bottom:1px solid #aaa;text-align:left}
</style><h1>Communication capture review</h1><p>Historical caller-supplied UART observations. Not raw bus frames or synchronized device clocks.</p>
<label>ECU <select id="role"><option>sensor</option><option>gateway</option><option>body</option><option>observer</option></select></label>
<p id="status" role="status">Loading validated capture</p><table><thead><tr><th>Sequence</th><th>Device uptime (ms)</th><th>Button</th><th>Commanded PWM (%)</th></tr></thead><tbody id="rows"></tbody></table><pre id="details"></pre>
<script>const by=id=>document.getElementById(id);let record;function render(){if(!record)return;const n=record.report.nodes[by('role').value];by('rows').replaceChildren();for(const e of n.observations){const tr=document.createElement('tr');for(const v of [e.sequence,e.device_uptime_ms,e.button,e.duty]){const td=document.createElement('td');td.textContent=v;tr.append(td)}by('rows').append(tr)}by('details').textContent=JSON.stringify({clock:n.clock_domain,markers:n.markers,capture_sha256:n.capture_sha256,report_sha256:record.sha256},null,2)}by('role').onchange=render;fetch('/api/v1/capture').then(r=>{if(!r.ok)throw Error('capture unavailable');return r.json()}).then(r=>{record=r;by('status').textContent=r.report.variant+' | historical | acceptance NOT RUN';render()}).catch(()=>{by('status').textContent='Capture unavailable'});</script></html>'''


def capture_server(root, variant, port=0):
    """Freeze a validated snapshot at startup; never accept paths from HTTP clients."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError('invalid loopback port')
    data = canonical_bytes(capture_report(root, variant))

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def log_message(self, *args):
            pass

        def reply(self, status, payload=b'', media='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', media)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(payload)

        def do_GET(self):
            if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
                self.reply(400)
            elif self.path == '/':
                self.reply(200, PAGE, 'text/html; charset=utf-8')
            elif self.path == RESOURCE:
                self.reply(200, data)
            else:
                self.reply(404)

        do_HEAD = do_GET

    return HTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('variant', choices=VARIANTS)
    parser.add_argument('--port', type=int, default=8768)
    args = parser.parse_args()
    with capture_server(args.capture, args.variant, args.port) as server:
        print(f'http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
