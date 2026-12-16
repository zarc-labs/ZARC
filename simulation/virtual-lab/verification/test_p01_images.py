# SPDX-License-Identifier: Apache-2.0
import struct
import tempfile
import unittest
from pathlib import Path
from p01_images import verify, FLASH_BASE

def record(address,kind,data=b""):
    b=bytes([len(data)])+address.to_bytes(2,"big")+bytes([kind])+data
    return ":"+(b+bytes([-sum(b)&255])).hex().upper()+"\n"

def fixture(root):
    # Two distinct load sections with a two-byte BIN gap. One initialized
    # RAM section has a flash LMA, while the VMA is in RAM.
    e=bytearray(264)
    struct.pack_into("<16sHHIIIIIHHHHHH",e,0,b"\x7fELF\x01\x01\x01"+b"\0"*9,
        2,40,1,FLASH_BASE|1,52,144,0,52,32,2,40,3,0)
    struct.pack_into("<8I",e,52,1,116,FLASH_BASE,FLASH_BASE,2,2,5,1)
    struct.pack_into("<8I",e,84,1,120,0x24000000,FLASH_BASE+4,2,2,6,1)
    e[116:118]=b"AB"; e[120:122]=b"CD"
    struct.pack_into("<10I",e,184,0,1,2,FLASH_BASE,116,2,0,0,1,0)
    struct.pack_into("<10I",e,224,0,1,2,0x24000000,120,2,0,0,1,0)
    paths=[root/"fw.elf",root/"fw.bin",root/"fw.hex"]
    paths[0].write_bytes(e); paths[1].write_bytes(b"AB\xff\xffCD")
    paths[2].write_text(record(0,4,b"\x08\x00")+record(0,0,b"AB")+record(4,0,b"CD")+record(0,1))
    return paths

class ImagesTests(unittest.TestCase):
    def test_equivalent_and_padding(self):
        with tempfile.TemporaryDirectory() as d:
            paths=fixture(Path(d))
            self.assertEqual(verify(*paths)["file_backed_bytes"],4)
            paths[1].write_bytes(b"AB\0\xffCD")
            with self.assertRaises(ValueError): verify(*paths)
    def test_wrong_hex_and_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            paths=fixture(Path(d))
            paths[2].write_text(record(0,4,b"\x08\x00")+record(0,0,b"AX")+record(4,0,b"CD")+record(0,1))
            with self.assertRaises(ValueError): verify(*paths)
            paths[2].write_text(":0000000100\n")
            with self.assertRaises(ValueError): verify(*paths)
    def test_truncated_elf(self):
        with tempfile.TemporaryDirectory() as d:
            paths=fixture(Path(d)); paths[0].write_bytes(b"bad")
            with self.assertRaises(ValueError): verify(*paths)
if __name__=="__main__": unittest.main()
