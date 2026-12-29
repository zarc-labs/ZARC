# SPDX-License-Identifier: Apache-2.0
"""A control corpus for the interoperability ceiling: prose versus code.

`tests/test_oaif6_interop_ledger.py` derives the highest evidence tier a ledger row may claim from
the source it cites. This module exists so that derivation can be shown to read behaviour rather
than narrative. Every function below carries the same tokens -- an encoder call, a socket call and
a mapping-row resolution -- and they differ only in whether those tokens are executed or merely
described. Nothing here is an implementation of anything; no ledger row may cite this file, and the
gate test asserts that grading these bodies yields no ceiling above DECLARATION.
"""


def docstring_only_encoder(bundle, interface):
    """Pack the frame with struct.pack( and send it over socket.socket( after bind() to AF_CAN.

    The mapping comes from projections(), and the row is reached through bundle.mapping(. None of
    that sentence is executable.
    """
    return bundle


def comment_only_encoder(bundle, interface):
    # struct.pack( the payload, socket.socket( the raw CAN link, .bind( the interface,
    # read bundle.mapping( and iterate projections() to find the row.
    return bundle


def loopback_shaped_argument(bundle, interface="socket.socket"):
    """The refusal shape a text scanner cannot tell from code: tokens as literals."""
    return [bundle, interface, "struct.pack(", "AF_CAN"]


def real_encoder(bundle, interface):
    """The positive control: this body does in fact encode, bind and resolve a row."""
    from struct import Struct
    import socket

    rows = bundle.mapping("CAN", "6.0.1", "0:001")
    payload = Struct("!I").pack(len(rows))
    link = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    link.bind(("127.0.0.1", 0))
    link.close()
    return payload, rows
