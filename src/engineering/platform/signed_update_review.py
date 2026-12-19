"""Offline signed declaration verification for an isolated update fixture."""
import hashlib
from .oci_layout import json_object
from .update_review import review_image


def verify_signed_update(payload, declaration_bytes, signature, trusted_public_key, *, target, current_revision):
    if not isinstance(declaration_bytes, bytes) or not 1 <= len(declaration_bytes) <= 4096:
        raise ValueError("invalid signed declaration size")
    if not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError("invalid signature size")
    if not isinstance(trusted_public_key, bytes) or len(trusted_public_key) != 32:
        raise ValueError("invalid trusted key size")
    import cryptography
    # Must equal the cryptography pin in .github/dependencies/platform-verification-requirements.txt:
    # a bump that leaves this literal behind turns four optional suites into silent skips rather than
    # a failure. tests/test_dependency_campaign_pins.py compares the two.
    if cryptography.__version__ != "51.0.1":
        raise ValueError("unsupported cryptography runtime version")
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(signature, declaration_bytes)
    except InvalidSignature as error:
        raise ValueError("declaration signature verification failed") from error
    declaration = json_object(declaration_bytes)
    report = review_image(payload, declaration, declaration.get("sha256"), target, current_revision)
    return {**report, "authenticity": "PASS for supplied trusted key", "algorithm": "Ed25519",
            "key_sha256": hashlib.sha256(trusted_public_key).hexdigest(),
            "declaration_sha256": hashlib.sha256(declaration_bytes).hexdigest(),
            "trust_provisioning": "NOT RUN", "boot_execution": "NOT RUN", "acceptance": "NOT RUN"}
