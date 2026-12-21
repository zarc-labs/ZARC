"""Resource-aware admission wrapper for the declared non-executable model fixture."""
# SPDX-License-Identifier: Apache-2.0
from .model_admission import admit_model
from .model_resource_budget import declare_resource_budget


def admit_model_with_resources(model, manifest, *, expected_manifest_sha256, runtime,
                               preprocessing, declaration, profile, now_ms):
    """Admit a model only together with an in-budget resource allocation.

    Authenticity/compatibility admission stays with ``admit_model``; the resource
    allocation is checked separately and bound to the exact admitted artifact, so a
    budget overflow cannot produce an active artifact. Nothing here authenticates a
    signature, measures a target or authorizes deployment.
    """
    admission = admit_model(model, manifest, expected_manifest_sha256=expected_manifest_sha256,
                            runtime=runtime, preprocessing=preprocessing)
    budget = declare_resource_budget(declaration, profile=profile, now_ms=now_ms)
    if budget["model_id"] != admission["model_id"] or budget["artifact_sha256"] != admission["artifact_sha256"]:
        raise ValueError("resource allocation is not bound to the admitted artifact")
    if budget["state"] == "OVER_BUDGET":
        raise ValueError("model resource admission refused: budget overflow in "
                         + ", ".join(budget["over_budget_dimensions"]))
    return {"admission": admission, "resource_budget": budget, "artifact_active": False,
            "deployment_authority": False, "acceptance": "NOT RUN"}
