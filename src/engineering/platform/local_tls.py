"""Local TLS peer verification using a socket pair; no remote endpoints."""
import hashlib
import socket
import ssl
from threading import Thread


def verify_local_peer(cert_file, key_file, trust_file, expected_name):
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.minimum_version = ssl.TLSVersion.TLSv1_2
    server.load_cert_chain(cert_file, key_file)
    client = ssl.create_default_context(cafile=trust_file)
    client.minimum_version = ssl.TLSVersion.TLSv1_2
    errors = []
    left, right = socket.socketpair()
    left.settimeout(3)
    right.settimeout(3)

    def serve():
        try:
            with server.wrap_socket(left, server_side=True) as peer:
                if peer.recv(1) != b"Q":
                    raise ValueError("unexpected local request")
                peer.sendall(b"A")
        except (OSError, ValueError) as error:
            errors.append(error)
        finally:
            left.close()

    worker = Thread(target=serve, daemon=True)
    worker.start()
    try:
        with client.wrap_socket(right, server_hostname=expected_name) as peer:
            cert = peer.getpeercert(binary_form=True)
            peer.sendall(b"Q")
            if peer.recv(1) != b"A":
                raise ValueError("unexpected local response")
            report = {"protocol": peer.version(), "peer_sha256": hashlib.sha256(cert).hexdigest(),
                      "trust_and_hostname": "PASS", "scope": "local TLS fixture",
                      "mutual_authentication": "NOT RUN", "acceptance": "NOT RUN"}
    finally:
        right.close()
        worker.join(timeout=4)
    if worker.is_alive() or errors:
        raise ValueError("local peer verification incomplete")
    return report
