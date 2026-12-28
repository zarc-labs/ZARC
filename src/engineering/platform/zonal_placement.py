# SPDX-License-Identifier: Apache-2.0
"""Review a declared zonal deployment against the architecture-class register.

This is the enforcement OAIF 6.0.0 assigns to the consumer: `governance/enforcement.json` marks
`OAIF2-086` and `OAIF2-087` as `EXTERNAL`, and those clauses are what a placement reviewer must
actually decide. It reads a declared deployment, never deploys one, and it grants nothing.

The four laws implemented here, each traced to the clause that states it:

* `OAIF2-086` -- a component states its substrate and what it sits inside; a placement is refused
  where the class declares no admission for the component's profile set, where the host substrate
  cannot hold the guest substrate, where a name repeats, where a component nests into itself, and
  where the deployment is empty because it would describe nothing.
* `OAIF2-087` -- a placement's timing and state obligations are read from the pinned contract the
  component names, not from the deployment's own prose, using the class order and mode set the
  interface schema declares. An obligation stricter than the ceiling of the class the component
  sits in must carry a stated reservation, and a pin this review was not given is a refusal rather
  than an "unchecked" row.
* `OAIF2-085` -- the containment relation must remain a strict order, so a nesting chain that loops
  back on itself is refused here at deployment scale as well as in the register.
* `OAIF2-088` -- a dependency reaching outside the operator's ownership is reported with the
  components it reaches through, a disconnected vehicle may not place an externally owned
  component, and the coverage verdict stays at `DECLARED_ONLY`: **a described architecture is not
  a supported or exercised platform**, which is why `supported` and `exercised` are false in every
  report this function returns.

Profile, ceiling, scope and isolation vocabularies come from `sdv_classes.vocabularies()`, which
reads them from the vendored schema bytes, so this reviewer cannot quietly outlive the edition it
claims to enforce.
"""
from __future__ import annotations

from typing import Any

from engineering.integration.oaif.conformance import CorpusError, authority, source_text
from engineering.platform import sdv_classes as SDV

SCHEMA = "zarc.zonal-placement-review/1"
COMPONENT_FIELDS = {"name", "class", "substrate", "inside", "profiles", "pin",
                    "claimed_timing_class", "reservation", "dependencies"}
MAX_COMPONENTS = 512

#: The contract's own ordering, strictest first. Index order is the ceiling comparison; it is read
#: from the schema rather than written here.
_COVERAGE_STATES = ("DECLARED_ONLY",)


def _refuse(out: list[str], component: str, clause: str, detail: str) -> None:
    out.append(f"{component} [{clause}]: {detail}")


def _read_pin(rel: str) -> dict[str, Any]:
    """The pinned contract document a component's obligations are read from."""
    from engineering.integration.oaif.conformance import read_source

    text = source_text(rel)
    reader = "restricted-yaml" if rel.endswith((".yaml", ".yml")) else "strict-json"
    return read_source(text, reader)


def _obligations(document: dict[str, Any]) -> dict[str, Any]:
    facets = document.get("facets") or {}
    timing = facets.get("timing") or {}
    state = facets.get("state") or {}
    return {
        "format": document.get("format"),
        "profiles": tuple(document.get("profiles") or ()),
        "timing_class": timing.get("class") if isinstance(timing, dict) else None,
        "state_mode": state.get("mode") if isinstance(state, dict) else None,
    }


def _chain(components: dict[str, dict[str, Any]], name: str) -> list[str]:
    """The containment chain from a component up, refusing a loop instead of recursing forever."""
    chain: list[str] = []
    seen: set[str] = set()
    cursor: str | None = name
    while cursor is not None:
        if cursor in seen:
            chain.append(f"!{cursor}")
            return chain
        seen.add(cursor)
        chain.append(cursor)
        cursor = components[cursor]["inside"]
    return chain


def review(deployment: dict[str, Any]) -> dict[str, Any]:
    """Grade one declared zonal deployment; return refusals, external reach and a capped verdict."""
    if not isinstance(deployment, dict) or set(deployment) != {
            "schema", "deployment_id", "vehicle_connected", "operator_scope", "components"}:
        raise CorpusError(f"{SCHEMA}: unsupported deployment document fields")
    if deployment["schema"] != SCHEMA:
        raise CorpusError(f"{SCHEMA}: unsupported schema {deployment['schema']!r}")
    refusals: list[str] = []
    components = deployment["components"]
    if not isinstance(components, list) or not components:
        refusals.append("deployment [OAIF2-086]: an empty deployment describes nothing")
        components = []
    if len(components) > MAX_COMPONENTS:
        raise CorpusError(f"{SCHEMA}: component inventory exceeded")
    if deployment["operator_scope"] not in SDV.vocabularies()["ownership"]:
        raise CorpusError(f"{SCHEMA}: operator_scope is not a declared ownership scope")

    rows: dict[str, dict[str, Any]] = {}
    for comp in components:
        if not isinstance(comp, dict) or set(comp) != COMPONENT_FIELDS:
            raise CorpusError(f"{SCHEMA}: a component does not declare the required fields")
        name = comp["name"]
        if name in rows:
            refusals.append(f"{name} [OAIF2-086]: component names must be unique")
        else:
            rows[name] = comp

    classes = SDV.by_id()
    lex = SDV.vocabularies()
    given = set(authority()["executed_paths"])
    placements: list[dict[str, Any]] = []

    for name, comp in sorted(rows.items()):
        cls = classes.get(comp["class"])
        if cls is None:
            refusals.append(f"{name} [OAIF2-085]: class {comp['class']!r} is not in the register")
            continue
        if comp["substrate"] not in cls["substrates"]:
            _refuse(refusals, name, "OAIF2-086",
                    f"class {cls['id']} declares no admission for substrate {comp['substrate']!r}")
        declared = set(comp["profiles"])
        if not declared <= set(cls["admits"]):
            _refuse(refusals, name, "OAIF2-086",
                    f"class {cls['id']} declares no admission for profiles "
                    f"{sorted(declared - set(cls['admits']))}")
        unknown = declared - set(lex["modes"])
        if unknown:
            _refuse(refusals, name, "OAIF2-087",
                    f"profiles {sorted(unknown)} are not in the mode set the schema declares")

        host = comp["inside"]
        ceiling = cls["timing_ceiling"]
        if host is not None:
            if host == name:
                refusals.append(f"{name} [OAIF2-086]: self-nesting is refused")
            elif host not in rows:
                refusals.append(f"{name} [OAIF2-087]: placed inside an unknown component {host!r}")
            else:
                chain = _chain(rows, name)
                if chain and chain[-1].startswith("!"):
                    refusals.append(f"{name} [OAIF2-085]: nesting chain loops back "
                                    f"through {' > '.join(chain)}")
                host_row = rows[host]
                host_cls = classes.get(host_row["class"])
                if host_cls is not None and host_cls["id"] not in cls["nests_into"]:
                    _refuse(refusals, name, "OAIF2-086",
                            f"{cls['id']} declares no admission to sit inside {host_cls['id']}")
                if host_cls is not None and comp["substrate"] not in SDV.SUBSTRATE_HOLD.get(
                        host_row["substrate"], ()):
                    _refuse(refusals, name, "OAIF2-086",
                            f"host substrate {host_row['substrate']!r} cannot hold "
                            f"{comp['substrate']!r}")
                if host_cls is not None:
                    ceiling = host_cls["timing_ceiling"]

        pin = comp["pin"]
        obligations: dict[str, Any] = {}
        if pin is None:
            _refuse(refusals, name, "OAIF2-087",
                    "no contract pin was given, so the obligation is refused rather than reported "
                    "as unchecked")
        elif pin not in given:
            _refuse(refusals, name, "OAIF2-087",
                    f"contract pin {pin!r} is not part of the pinned release this review holds")
        else:
            obligations = _obligations(_read_pin(pin))
            if obligations["format"] != authority()["format"]:
                _refuse(refusals, name, "OAIF2-087",
                        f"pinned contract declares format {obligations['format']!r}, not "
                        f"{authority()['format']!r}")
            if comp["claimed_timing_class"] is not None and \
                    comp["claimed_timing_class"] != obligations["timing_class"]:
                _refuse(refusals, name, "OAIF2-087",
                        f"the deployment describes {comp['claimed_timing_class']!r} but the pinned "
                        f"contract {pin} obligates {obligations['timing_class']!r}")
            stricter = (obligations["timing_class"] in lex["timing"]
                        and lex["timing"].index(obligations["timing_class"])
                        < lex["timing"].index(ceiling))
            if stricter and not str(comp["reservation"]).strip():
                _refuse(refusals, name, "OAIF2-087",
                        f"a {obligations['timing_class']} obligation exceeds the "
                        f"{ceiling} ceiling of its class with no stated reservation")

        placements.append({"component": name, "class": cls["id"], "substrate": comp["substrate"],
                           "inside": comp["inside"], "timing_ceiling": ceiling,
                           "assumption": cls["assumption"], "pin": pin,
                           "obligation": obligations.get("timing_class"),
                           "ownership": cls["ownership"]})

    external: list[dict[str, Any]] = []
    for name, comp in sorted(rows.items()):
        for dep in comp["dependencies"]:
            if set(dep) != {"to", "scope"}:
                raise CorpusError(f"{SCHEMA}: a dependency must state its target and scope")
            target = dep["to"]
            if target in rows:
                continue
            if dep["scope"] not in lex["ownership"]:
                _refuse(refusals, name, "OAIF2-088", f"dependency scope {dep['scope']!r} is undeclared")
                continue
            external.append({"from": name, "reaches": target, "scope": dep["scope"],
                             "reaches_through": _chain(rows, name)})

    if deployment["vehicle_connected"] is False:
        for row in placements:
            if row["ownership"] not in ("local", "vehicle"):
                _refuse(refusals, row["component"], "OAIF2-088",
                        f"a disconnected vehicle places a {row['ownership']}-owned class "
                        f"{row['class']!r}")

    register_defects = SDV.validate_register()
    return {
        "schema": SCHEMA,
        "deployment_id": deployment["deployment_id"],
        "release": authority()["release"],
        "format": authority()["format"],
        "refusals": refusals,
        "placements": placements,
        "external_dependencies": external,
        "register_defects": register_defects,
        "coverage": {
            "claim": "DECLARED_ONLY",
            "admissible_states": _COVERAGE_STATES,
            "supported": False,
            "exercised": False,
            "limit": ("A described zonal architecture. No platform is reported as supported or "
                      "exercised, no deployment was performed, and no timing obligation was "
                      "measured against physical hardware."),
        },
        "deployment_authority": False,
        "acceptance": "NOT RUN",
    }


__all__ = ["COMPONENT_FIELDS", "MAX_COMPONENTS", "SCHEMA", "review"]
