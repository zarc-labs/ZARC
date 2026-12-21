# SPDX-License-Identifier: Apache-2.0
"""Resolved production AI configuration: online learning is excluded from admission.

ZARC-TEC-005 binds a resolved production configuration to exactly one admitted
model revision and refuses every declaration that leaves an online-learning or
unapproved-modification path open. The approved revision lifecycle
(ZARC-ADOPT-068/ZARC-ADOPT-061), the production provider configuration and the
exclusion of online learning across deployed runtime instances remain external
obligations; this resolution grants no deployment authority.
"""
from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest

SCHEMA = "zarc.production-ai-configuration/1"
CONFIGURATION_FIELDS = ("schema", "configuration_id", "runtime", "preprocessing",
                        "model_manifest_sha256", "approved_revision_ref",
                        "online_learning", "admission_sha256")
RUNTIMES = ("reference/1", "PyTorch/2.13.0+cpu")
PREPROCESSING = "identity-1"
ONLINE_LEARNING_DISABLED = "DISABLED"


def resolve_production(configuration, *, admission):
    """Resolve one production configuration against its bound admission report."""
    validate_exact_fields(configuration, CONFIGURATION_FIELDS, "production configuration")
    if (configuration["schema"] != SCHEMA
            or not is_valid_identifier(configuration["configuration_id"])
            or not is_valid_identifier(configuration["approved_revision_ref"])
            or configuration["runtime"] not in RUNTIMES
            or configuration["preprocessing"] != PREPROCESSING
            or not valid_digest(configuration["model_manifest_sha256"])
            or not valid_digest(configuration["admission_sha256"])):
        raise ValueError("invalid production configuration identity")
    if configuration["online_learning"] != ONLINE_LEARNING_DISABLED:
        raise ValueError("online learning not excluded")
    if (not isinstance(admission, dict)
            or admission.get("admission") != "MATCHED_DECLARED_CONTRACT"
            or admission.get("deployment_authority") is not False
            or admission.get("manifest_sha256") != configuration["model_manifest_sha256"]
            or admission.get("runtime") != configuration["runtime"]
            or admission.get("preprocessing") != configuration["preprocessing"]):
        raise ValueError("admission does not bind the production configuration")
    if sha256_object(admission) != configuration["admission_sha256"]:
        raise ValueError("admission report digest mismatch")
    return {"schema": "zarc.production-ai-resolution/1",
            "configuration_id": configuration["configuration_id"],
            "runtime": configuration["runtime"],
            "preprocessing": configuration["preprocessing"],
            "model_manifest_sha256": configuration["model_manifest_sha256"],
            "approved_revision_ref": configuration["approved_revision_ref"],
            "online_learning": ONLINE_LEARNING_DISABLED,
            "online_learning_excluded": True,
            "admission": "MATCHED_DECLARED_CONTRACT",
            "deployment_authority": False,
            "revision_lifecycle": "REFERENCE_ONLY",
            "acceptance": "NOT RUN"}
