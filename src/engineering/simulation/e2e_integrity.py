# SPDX-License-Identifier: Apache-2.0
"""ZARC synthetic E2E reference, not AUTOSAR E2E or a safety/security claim."""
import struct
from zlib import crc32
from ._utilities import require_bounded_integer

HEADER = struct.Struct('!IIIH')
MAX_PAYLOAD = 256


def uint32(n):
    return require_bounded_integer(n, 0, 4294967295, 'identifier or counter')



def encode(data_id, epoch, sequence, payload):
    for n in (data_id, epoch, sequence):
        uint32(n)
    if not epoch or not sequence or type(payload) is not bytes or not 1 <= len(payload) <= MAX_PAYLOAD:
        raise ValueError('frame fields')
    data = HEADER.pack(data_id, epoch, sequence, len(payload)) + payload
    return data + struct.pack('!I', crc32(data))


class Receiver:
    def __init__(self, data_id, epoch):
        self.data_id = uint32(data_id)
        self.epoch = uint32(epoch)
        if not self.epoch:
            raise ValueError('epoch')
        self.sequence = 0

    def receive(self, frame):
        if type(frame) is not bytes or not HEADER.size + 5 <= len(frame) <= HEADER.size + MAX_PAYLOAD + 4:
            raise ValueError('frame size')
        data_id, epoch, seq, length = HEADER.unpack_from(frame)
        if (data_id != self.data_id or epoch != self.epoch or
                seq != self.sequence + 1 or length != len(frame) - HEADER.size - 4
                or crc32(frame[:-4]) != int.from_bytes(frame[-4:], 'big')):
            raise ValueError('integrity, identity or sequence failure')
        self.sequence = seq
        return frame[HEADER.size:-4]

    def restart(self, epoch):
        if uint32(epoch) <= self.epoch:
            raise ValueError('stale epoch')
        self.epoch, self.sequence = epoch, 0
