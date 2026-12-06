"""Build scoped diagnostic replay derivatives from a verified vehicle envelope."""
# SPDX-License-Identifier: MIT
import argparse
from html import escape
import re
from pathlib import Path

from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from . import diagnostic_dashboard as dashboard
from .diagnostic_console import read_json
from .diagnostic_session import DiagnosticSessions
from .provider import ROLES, VARIANTS

SCHEMA = "zarc.diagnostic-campaign/1"
RUNS = {"first": "a", "second": "b"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load_presentation(bundle, pin):
    from .vehicle_presentation import presentation
    return presentation(bundle, pin)


def create_scene(data, variant, run):
    from .vehicle_scene import make_scene
    return make_scene(data, variant, run)


def build(bundle, manifest_pin, source_commit, topology, coverage, configuration_pin,
          policy, principal, roles):
    """Use the existing verifier and capture reader; never execute native code."""
    require(type(manifest_pin) is str and re.fullmatch(r"[0-9a-f]{64}", manifest_pin)
            and type(source_commit) is str and re.fullmatch(r"[0-9a-f]{40}", source_commit),
            "invalid trusted source pins")
    require(sha256_object({"topology": topology, "coverage": coverage}) == configuration_pin,
            "configuration digest mismatch")
    require(type(policy) is dict and set(policy) == {"grants", "max_sessions", "idle_ms", "lifetime_ms"},
            "invalid local policy")
    require(type(roles) in (tuple, list) and 0 < len(roles) <= len(ROLES)
            and all(type(r) is str and r in ROLES for r in roles)
            and len(set(roles)) == len(roles), "invalid role selection")
    selected = [r for r in ROLES if r in roles]
    bundle = Path(bundle)
    data = load_presentation(bundle, manifest_pin)
    require(data.get("schema") == "zarc.vehicle-presentation/1"
            and data.get("source_commit") == source_commit
            and data.get("manifest_sha256") == manifest_pin
            and data.get("environment") == "SIL" and data.get("mode") == "RECORDED_REPLAY"
            and data.get("integrity") == "PASS" and data.get("acceptance") == "NOT RUN"
            and data.get("conformance") == "C0", "verified envelope scope mismatch")
    cases = []
    for variant in VARIANTS:
        for run, folder in RUNS.items():
            nodes = data["variants"][variant]["runs"][run]
            require(set(nodes) == set(ROLES), "unexpected role inventory")
            pins = {role: nodes[role]["sha256"] for role in ROLES}
            # Fixed logical batch clock for reproducibility, not a live session clock.
            api = DiagnosticSessions(topology, coverage, bundle / variant / folder,
                                     variant, pins, clock=lambda: 0, **policy)
            report = dashboard.build(api, principal, selected)
            scene = create_scene(data, variant, run)
            extra = scene.get("extras", {})
            require(extra.get("manifest_sha256") == manifest_pin and extra.get("source_commit") == source_commit
                    and extra.get("run") == run, "generated scene provenance mismatch")
            link = dashboard.link_scene(report, report["record_sha256"], scene, sha256_object(scene))
            cases.append({"variant": variant, "run": run, "dashboard": report, "scene_link": link})
    # Detect changes to the complete envelope while deriving the reports.
    require(load_presentation(bundle, manifest_pin) == data, "envelope changed during campaign")
    record = {"schema": SCHEMA, "source_commit": source_commit, "manifest_sha256": manifest_pin,
              "configuration_sha256": configuration_pin, "roles": selected, "cases": cases,
              "mode": "RECORDED_REPLAY", "audit_clock": "FIXED_LOGICAL_BATCH",
              "native_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": sha256_object(record)}


def write(output, campaign, expected_sha256):
    """Write new local derivative files, with no full scene or unselected role export."""
    record = dashboard.verified(campaign, expected_sha256)
    require(record.get("schema") == SCHEMA and record.get("mode") == "RECORDED_REPLAY"
            and record.get("acceptance") == "NOT RUN" and record.get("native_execution") == "NOT RUN",
            "invalid campaign scope")
    cases = record["cases"]
    require([(c["variant"], c["run"]) for c in cases] == [(v, r) for v in VARIANTS for r in RUNS],
            "invalid campaign inventory")
    files = {"campaign.json": canonical_bytes(campaign) + b"\n"}
    links = []
    for case in cases:
        report, link = case["dashboard"], case["scene_link"]
        data = dashboard.project(report, report["record_sha256"])
        association = dashboard.verified(link, link["record_sha256"])
        require(data["scope"]["variant"] == case["variant"]
                and data["scope"]["configuration_sha256"] == record["configuration_sha256"]
                and set(data["roles"]) == set(record["roles"])
                and association.get("dashboard_sha256") == report["record_sha256"]
                and association.get("reverse_authority") is False, "inconsistent campaign case")
        folder = case["variant"] + "-" + case["run"]
        files[folder + "/index.html"] = dashboard.render(report, report["record_sha256"]).encode("utf-8")
        files[folder + "/report.json"] = canonical_bytes(report) + b"\n"
        files[folder + "/scene-link.json"] = canonical_bytes(link) + b"\n"
        links.append('<li><a href="' + folder + '/index.html">' + folder + '</a></li>')
    html = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>ZARC diagnostic campaign</title>'
            '<h1>ZARC diagnostic replay campaign</h1><p>Recorded evidence only. Native execution NOT RUN. '
            'Acceptance NOT RUN. No live control.</p><p>Campaign SHA-256: <code>' + escape(expected_sha256)
            + '</code></p><ul>' + ''.join(links) + '</ul><p><a href="campaign.json">Campaign evidence</a></p></html>')
    files["index.html"] = html.encode("utf-8")
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, value in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as target:
            target.write(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "topology", "coverage", "local-policy", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("manifest-sha256", "source-commit", "configuration-sha256", "principal"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--roles", nargs="+", choices=ROLES, required=True)
    args = parser.parse_args()
    require(not args.out.resolve().is_relative_to(args.bundle.resolve()), "output must be outside source bundle")
    campaign = build(args.bundle, args.manifest_sha256, args.source_commit,
                     read_json(args.topology), read_json(args.coverage), args.configuration_sha256,
                     read_json(args.local_policy), args.principal, args.roles)
    write(args.out, campaign, campaign["record_sha256"])


if __name__ == "__main__":
    main()
