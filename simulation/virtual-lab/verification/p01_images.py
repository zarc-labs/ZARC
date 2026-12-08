# SPDX-License-Identifier: MIT
"""Strict STM32H743 ELF32/Intel HEX/BIN file-backed load image equivalence.

The link-time load address (LMA), not the initialized RAM VMA, identifies
flash bytes. NOBITS memory is not a flash payload. The selected Zephyr BIN
uses erased-byte 0xff padding where HEX contains no data. This verifies
retained image contents, not a simulator memory readback or physical flash.
"""
import hashlib
from pathlib import Path
import struct

FLASH_BASE=0x08000000
FLASH_LIMIT=0x08200000
MAX_FILE=32*1024*1024

def read_bounded(path):
    if not path.is_file() or not 0<path.stat().st_size<=MAX_FILE:
        raise ValueError(f"missing or oversized image: {path}")
    return path.read_bytes()

def image_put(data,address,payload):
    if not FLASH_BASE<=address<FLASH_LIMIT or address+len(payload)>FLASH_LIMIT:
        raise ValueError("load address outside selected STM32H743 flash")
    for offset,value in enumerate(payload,address):
        if offset in data:
            raise ValueError("overlapping load bytes")
        data[offset]=value

def elf_image(raw):
    if len(raw)<52:
        raise ValueError("truncated ELF header")
    ident,kind,machine,version,entry,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,strings=struct.unpack_from("<16sHHIIIIIHHHHHH",raw)
    if (ident[:7]!=b"\x7fELF\x01\x01\x01" or kind!=2 or machine!=40 or version!=1 or
        ehsize!=52 or phsize!=32 or shsize!=40 or not 0<phnum<1024 or not 0<shnum<65535 or
        phoff+phsize*phnum>len(raw) or shoff+shsize*shnum>len(raw)):
        raise ValueError("unsupported or malformed ARM ELF32 executable")
    if not FLASH_BASE<=entry&~1<FLASH_LIMIT:
        raise ValueError("entry outside selected flash")
    segments=[]
    for i in range(phnum):
        t,off,va,pa,fs,ms,perm,align=struct.unpack_from("<8I",raw,phoff+i*phsize)
        if t==1 and fs:
            if fs>ms or off+fs>len(raw):
                raise ValueError("invalid load segment")
            segments.append((off,va,pa,fs))
    data={}
    for i in range(shnum):
        name,t,flags,va,off,size,link,info,align,entsize=struct.unpack_from("<10I",raw,shoff+i*shsize)
        if not flags&2 or t==8 or not size:
            continue
        if off+size>len(raw):
            raise ValueError("truncated allocated section")
        parents=[s for s in segments if s[0]<=off and off+size<=s[0]+s[3]
                 and s[1]<=va and va+size<=s[1]+s[3] and off-s[0]==va-s[1]]
        if len(parents)!=1:
            raise ValueError("allocated file-backed section lacks unique load mapping")
        o,v,p,n=parents[0]
        image_put(data,p+off-o,raw[off:off+size])
    if not data or min(data)!=FLASH_BASE or (entry&~1) not in data:
        raise ValueError("missing selected flash base or entry bytes")
    return data,entry

def hex_image(raw):
    upper=0
    data={}
    eof=False
    start=None
    for line in raw.decode("ascii").splitlines():
        if eof or not line.startswith(":") or len(line)>521:
            raise ValueError("malformed HEX line or bytes after EOF")
        record=bytes.fromhex(line[1:])
        if len(record)<5 or len(record)!=record[0]+5 or sum(record)&255:
            raise ValueError("invalid Intel HEX length or checksum")
        address=int.from_bytes(record[1:3],"big")
        kind=record[3]
        payload=record[4:-1]
        if kind==0:
            if not payload or address+len(payload)>65536:
                raise ValueError("invalid data record")
            image_put(data,upper+address,payload)
        elif kind==4 and address==0 and len(payload)==2:
            upper=int.from_bytes(payload,"big")<<16
        elif kind==5 and address==0 and len(payload)==4 and start is None:
            start=int.from_bytes(payload,"big")
            if not FLASH_BASE<=(start&~1)<FLASH_LIMIT:
                raise ValueError("invalid HEX entry address")
        elif kind==1 and address==0 and not payload:
            eof=True
        else:
            raise ValueError("unsupported Intel HEX record")
    if not eof or not data:
        raise ValueError("missing HEX data or EOF")
    return data,start

def verify(elf,bin_path,hex_path):
    a,entry=elf_image(read_bounded(elf))
    h,hex_entry=hex_image(read_bounded(hex_path))
    if hex_entry is not None and hex_entry!=entry:
        raise ValueError("HEX and ELF entry addresses differ")
    if a!=h:
        raise ValueError("ELF loadable sections and HEX bytes differ")
    base=min(a); end=max(a)+1
    binary=read_bounded(bin_path)
    if len(binary)!=end-base:
        raise ValueError("BIN extent mismatch")
    expected=bytearray(b"\xff"*(end-base))
    for address,value in a.items():
        expected[address-base]=value
    if binary!=expected:
        raise ValueError("BIN content or erased-byte padding mismatch")
    return {"flash_base":hex(base),"flash_end_exclusive":hex(end),
            "file_backed_bytes":len(a),"bin_bytes":len(binary),
            "gap_fill":"0xff","normalized_image_sha256":hashlib.sha256(expected).hexdigest(),
            "scope":"retained loadable image bytes; no physical readback"}
