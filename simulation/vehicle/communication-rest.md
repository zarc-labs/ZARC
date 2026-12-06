# VDC communication — HTTPS resource

WP16 local synthetic fixture only. `communication_rest.https_fixture` exposes
`GET` and `HEAD /api/v1/observations` over HTTPS on IPv4 loopback, using a
caller-supplied certificate and key. The response is the canonical fixture
snapshot; unsupported resources and write methods are refused. There is no
vehicle command endpoint or production authentication claim. The certificate
is not bundled: tests generate a temporary local certificate with OpenSSL.

The local tests exercise certificate trust, rejection of an untrusted
certificate, response and method semantics, and an independent curl client
when installed. OpenSSL/curl availability is checked explicitly. No production
PKI, authorization, remote deployment or independent automotive conformance
claim. Run the existing communication test discovery command in
communication-ipc.md.
