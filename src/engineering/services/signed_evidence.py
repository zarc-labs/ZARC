"""Verify the existing alpha evidence record plus externally pinned detached signer."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_bytes
from .evidence import verify
from .trust import read_exact,verify_detached,MAX_RECORD,MAX_KEY,SIGNATURE_BYTES

def verify_signed(root,signature_path,public_key_path,trusted_key_digest):
    if root.is_symlink():raise ValueError("invalid evidence root")
    data=read_exact(root/"record.json",MAX_RECORD)
    trust=verify_detached(data,read_exact(signature_path,SIGNATURE_BYTES),
                          read_exact(public_key_path,MAX_KEY),trusted_key_digest)
    verified=verify(root,sha256_bytes(data))
    return {**verified,"signature":trust["signature"],"algorithm":trust["algorithm"],
            "trusted_key_sha256":trust["trusted_key_sha256"],
            "signed_record_sha256":trust["signed_record_sha256"]}
