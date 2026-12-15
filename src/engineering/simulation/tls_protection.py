# SPDX-License-Identifier: Apache-2.0
"""Opt-in TLS 1.3 provider using OpenSSL; trust material belongs to the caller."""
import ssl


def client_context(cafile, *, certfile=None, keyfile=None):
    if (certfile is None) != (keyfile is None):
        raise ValueError('certificate and key must be supplied together')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.load_verify_locations(cafile=cafile)
    if certfile is not None:
        context.load_cert_chain(certfile, keyfile)
    return context


def server_context(cafile, certfile, keyfile):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=cafile)
    context.load_cert_chain(certfile, keyfile)
    return context


def admitted(stream):
    """Call after handshake; reject absent peer certificate or wrong edition."""
    if not isinstance(stream, ssl.SSLSocket):
        raise ValueError('TLS stream required')
    if (stream.context.verify_mode != ssl.CERT_REQUIRED
            or stream.version() != 'TLSv1.3' or not stream.getpeercert(binary_form=True)
            or (not stream.server_side and not stream.context.check_hostname)):
        raise ValueError('unverified TLS stream')
    return stream
