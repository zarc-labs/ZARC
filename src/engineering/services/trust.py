"""Detached Ed25519 verification using an admitted local OpenSSL provider."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import sha256_bytes

MAX_RECORD=2*1024*1024
MAX_KEY=16384
SIGNATURE_BYTES=64

def read_exact(path:Path, maximum:int)->bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size>maximum:
        raise ValueError("unavailable or oversized trust input")
    raw=path.read_bytes()
    if not raw or len(raw)>maximum:raise ValueError("empty or oversized trust input")
    return raw

def openssl(*args):
    try:
        p=subprocess.run(["openssl",*map(str,args)],stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError("admitted signature provider unavailable") from exc
    if p.returncode!=0:raise ValueError("signature provider rejected the operation")
    return p.stdout

def verify_detached(data:bytes, signature:bytes, public_pem:bytes, trusted_key_digest:str):
    if not isinstance(data,bytes) or not 1<=len(data)<=MAX_RECORD or len(signature)!=SIGNATURE_BYTES or not 1<=len(public_pem)<=MAX_KEY:
        raise ValueError("invalid signature input")
    if sha256_bytes(public_pem)!=trusted_key_digest:
        raise ValueError("public key does not match external trust anchor")
    with TemporaryDirectory(prefix="zarc-signature-") as tmp:
        root=Path(tmp);record=root/"record";sig=root/"signature";key=root/"public.pem"
        record.write_bytes(data);sig.write_bytes(signature);key.write_bytes(public_pem)
        info=openssl("pkey","-pubin","-in",key,"-text","-noout","--")
        if not info.startswith(b"ED25519 Public-Key:"):
            raise ValueError("unadmitted key algorithm")
        openssl("pkeyutl","-verify","-rawin","-pubin","-inkey",key,"-in",record,"-sigfile",sig,"--")
    return {"signature":"PASS","algorithm":"Ed25519","trusted_key_sha256":trusted_key_digest,
            "signed_record_sha256":sha256_bytes(data),"acceptance":"NOT RUN"}

def sign_development(data:bytes, private_key:Path):
    """Explicit local operation; caller owns a development private key.

    No key creation, credential persistence, approval, or production identity.
    """
    if not isinstance(data,bytes) or not 1<=len(data)<=MAX_RECORD:
        raise ValueError("invalid signing input")
    if private_key.is_symlink() or not private_key.is_file() or private_key.stat().st_size>MAX_KEY:
        raise ValueError("invalid development key")
    with TemporaryDirectory(prefix="zarc-signature-") as tmp:
        root=Path(tmp);record=root/"record";sig=root/"signature"
        record.write_bytes(data)
        public=openssl("pkey","-in",private_key,"-pubout")
        info=openssl("pkey","-in",private_key,"-text","-noout")
        if not info.startswith(b"ED25519 Private-Key:"):
            raise ValueError("unadmitted key algorithm")
        openssl("pkeyutl","-sign","-rawin","-inkey",private_key,"-in",record,"-out",sig)
        signature=read_exact(sig,SIGNATURE_BYTES)
        verify_detached(data,signature,public,sha256_bytes(public))
        return signature
