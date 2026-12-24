# SPDX-License-Identifier: Apache-2.0
"""Explicit offline verification of the three pinned OAIF review checkouts.

Run only with trusted developer checkouts. This tool is not an admission gate,
and does not download, install, deploy or publish anything.

``OAIF_SOURCE`` and ``OAIF_CONTRACT_REFERENCE`` below are historical attestations
of the review checkouts this tool measured, not the current authority. They are
deliberately not repointed to a newer candidate, because that would falsify what
this tool measured. The single authority record a future re-pin lands on, and the
register of every such site, is
``engineering.tooling.verification.oaif_revision_authority``.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

# Support the documented direct script invocation and the canonical module route.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from engineering.tooling.verification.oaif_provider_graph_native import verify_native_graph  # late import: the path is prepared above

ZARC_SOURCE = "b4def253042963a69392ce7fc6810441f5b57d59"
OAIF_SOURCE = "3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01"
# Older artifact identity embedded in the already-reviewed producer reports.
OAIF_CONTRACT_REFERENCE = "0741c52b534628dc2db5bd291031c0db177e5a1f"
STUDIO_SOURCE = "0ba84154a73a12118b5331da13543d2ed4c5f824"
ALLOWED_RUNNER_UPDATES = {
    "src/engineering/tooling/verification/check_oaif_consumer_review.py",
    "docs/design/engineering-services/oaif-consumer-integration-review.md",
    "docs/design/engineering-services/oaif-consumer-trace-review.md",
    "docs/design/engineering-services/oaif-baseline-review-worklist-2026-12-15.md",
}

# Invoke ZARC producers in a separate interpreter. Reuse committed test
# fixtures rather than silently supplying a second implementation.
PRODUCE = r"""
import json
from pathlib import Path
import sys
from engineering.local_exchange.serialization import canonical_bytes
from engineering.simulation.host_resources import measure_host_workload
from engineering.simulation.oaif_host_review import (
    project_host_domain_review, project_host_process_review)
from tests.simulation.test_oaif_review import OAIFReviewTests
from tests.simulation.test_oaif_collection_review import CollectionReviewTests
from tests.simulation.test_oaif_host_review import (
    domain_fixture, pinned, projection, context_for)

out = Path(sys.argv[1])
basic = OAIFReviewTests()
basic.setUp()
collection = CollectionReviewTests()
collection.setUp()
domain = domain_fixture()
unavailable = domain_fixture()
unavailable["observations"]["energy"].update(
    status="UNAVAILABLE", selection=None, reason="not allocated",
    before=None, after=None, delta=None)
measured = measure_host_workload(lambda i: sum(range(20)),
    samples=1, deadline_ns=10**12, workload_id="review-fixture",
    source_commit="a"*40, configuration_sha256="b"*64)
# A declared synthetic enclosure for adapter testing, not calibrated timing.
context = context_for(measured, enclosure_start_ns=0,
    enclosure_end_ns=measured["record"]["wall_elapsed_ns"]+1000000)
reports = {
    "diagnostic-partial": basic.diagnostic_review(),
    "diagnostic-empty": basic.diagnostic_review([], domains={}),
    "diagnostic-collection": collection.project(),
    "sampled-memory": basic.memory_review(
        [{"region_id":"stack0","time_ms":10,"used_bytes":0}]),
    "host-domain": projection(project_host_domain_review, pinned(domain)),
    "host-domain-unavailable": projection(project_host_domain_review, pinned(unavailable)),
    "host-process": projection(project_host_process_review, measured, context),
}
inventory = []
for name, envelope in reports.items():
    path = out / (name+".json")
    path.write_bytes(canonical_bytes(envelope["record"]))
    inventory.append({"name": name, "record_sha256": envelope["record_sha256"]})
print(json.dumps(inventory))
"""

# The actual, pinned OAIF validator runs in its own interpreter and checkout.
VALIDATE = r"""
import json
from pathlib import Path
import sys
from conformance.measurement import (
    DIAGNOSTIC, MEASUREMENT, admit_diagnostic, admit_measurement,
    correlate, counter_delta)
r = json.loads(Path(sys.argv[1]).read_bytes())
rows, source = r["records"], r["source_summary"]
contract = r["target"]["contract"]
if contract == DIAGNOSTIC:
    if not all(admit_diagnostic(row) for row in rows):
        raise SystemExit("diagnostic admission refused")
    status, groups = correlate(source["allocation"], rows)
    if status != "OK":
        raise SystemExit("correlation refused")
    expected = [{
        "correlation": g["correlation_id"],
        "received": sorted(x["source"] for x in g["records"]),
        "missing": g["missing_sources"],
        "completeness": "COMPLETE" if g["complete"] else "INCOMPLETE",
    } for g in source["correlations"]]
    if groups != expected:
        raise SystemExit("correlation differs from source")
    pairs = 0
elif contract == MEASUREMENT:
    if not all(admit_measurement(row) for row in rows):
        raise SystemExit("measurement admission refused")
    pairs = 0
    for p in source.get("counter_pairs", []):
        status, value = counter_delta(rows[p["before_index"]], rows[p["after_index"]])
        if status != "OK" or value != p["source_delta"]:
            raise SystemExit("counter delta differs from source")
        pairs += 1
else:
    raise SystemExit("unknown contract")
print(json.dumps({"rows":len(rows),"counter_pairs":pairs}))
"""


def call(args, cwd, *, env=None, timeout=120):
    result = subprocess.run([str(x) for x in args], cwd=cwd, env=env,
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Keep test diagnostics for the developer, but do not publish records.
        raise RuntimeError(f"{args[0]} exited {result.returncode}: "
                           f"{result.stderr[-6000:]} {result.stdout[-3000:]}")
    return result.stdout


def git(root, *args):
    return call(["git", *args], root).strip()


def clean_checkout(root, reference, *, allow_runner=False):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("checkout root required")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("clean checkout required")
    head = git(root, "rev-parse", "HEAD")
    if allow_runner:
        git(root, "merge-base", "--is-ancestor", reference, head)
        changes = git(root, "diff", "--name-status", reference, head)
        if any(line.split("\t", 1)[0] != "M" or
               line.split("\t", 1)[1] not in ALLOWED_RUNNER_UPDATES
               for line in changes.splitlines()):
            raise ValueError("ZARC source changed after integration snapshot")
    elif head != reference:
        raise ValueError("checkout revision does not match review reference")
    return head


def python_env(root, *, zarc=False):
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"] = os.pathsep.join(map(str, (root / "src", root) if zarc else (root,)))
    return env


def native_checks(zarc, work, cc, cxx):
    core = zarc / "src/runtime/core"
    include = "-I" + str(core / "include")
    flags = ["-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
             "-fsanitize=undefined", "-fno-sanitize-recover=all", include]
    probe = work / "numeric-test.c"
    probe.write_text('#include <stdio.h>\n'
                     '#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d\\n", __LINE__); return 1; } } while (0)\n'
                     '#include "test_numeric.h"\nint main(void) { return numeric_test(); }\n',
                     encoding="utf-8")
    suites = []
    for compiler, language, standard in ((cc, "c", "c11"), (cxx, "c++", "c++17")):
        executable = work / ("numeric-" + standard)
        call([compiler, "-x", language, "-std="+standard, *flags,
              "-I"+str(core / "tests"), probe, "-o", executable], zarc)
        call([executable], zarc)
        suites.append("numeric-"+standard)
    for name in ("service_descriptor", "interop_profile"):
        executable = work / name
        call([cc, "-std=c11", *flags, core / "src" / (name+".c"),
              core / "tests" / ("test_"+name+".c"), "-o", executable], zarc)
        call([executable], zarc)
        suites.append(name)
    executable = work / "oaif-compatibility-campaign"
    call([cc, "-std=c11", *flags, "-I"+str(core / "tests"),
          core / "src/service_descriptor.c", core / "src/interop_profile.c",
          zarc / "src/engineering/tooling/verification/oaif_compatibility_campaign.c",
          "-o", executable], zarc)
    campaign = call([executable], zarc).strip()
    if campaign != "lifecycle=1728 provider=11520 total=13248 PASS":
        raise ValueError("unexpected native compatibility campaign output")
    suites.append("oaif-compatibility-campaign")
    return suites, campaign


def provider_mapping_checks(zarc, oaif, work, cc, node):
    report = json.loads(call([node,
        zarc / "src/engineering/tooling/verification/check_oaif_provider_mapping.mjs",
        oaif], zarc))
    if (report.get("status") != "PASS" or report.get("cases") != 69 or
            report.get("oaif_commit") != OAIF_SOURCE or
            report.get("authorization") != "NOT_GRANTED" or
            report.get("normative_admission") is not False or
            report.get("native_execution") != "NOT_RUN"):
        raise ValueError("unexpected provider mapping review result")
    request = report["native_request"]
    fields = ("peer", "version", "direction", "role_mask", "mandatory",
              "realized", "limit", "semantics")
    values = [request["expected"][k] for k in fields] + [
        request["roles"], request["direction"]]
    if values != [4, 1, 2, 3, 2147483649, 2147483649, 16, 7, 3, 2]:
        raise ValueError("unexpected synthetic native request")
    core = zarc / "src/runtime/core"
    executable = work / "oaif-provider-mapping-probe"
    call([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic",
          "-Werror", "-fsanitize=undefined", "-fno-sanitize-recover=all",
          "-I"+str(core / "include"), "-I"+str(core / "tests"),
          core / "src/service_descriptor.c", core / "src/interop_profile.c",
          zarc / "src/engineering/tooling/verification/oaif_provider_mapping_probe.c",
          "-o", executable], zarc)
    checks = [
        (values, "PREVIEW_ONLY limit=16 original_unchanged=true"),
        (values[:7] + [8] + values[8:], "REFUSED identity"),
        (values[:8] + [4, 2], "REFUSED role"),
        (values[:9] + [1], "REFUSED direction"),
    ]
    for args, expected in checks:
        if call([executable, *args], zarc).strip() != expected:
            raise ValueError("native provider handoff mismatch")
    return {"node_review": report, "native_synthetic_checks": len(checks),
            "status": "PASS", "authorization": "NOT_GRANTED"}


def run(zarc, oaif, studio, cc, cxx, node):
    revisions = {
        "zarc": clean_checkout(zarc, ZARC_SOURCE, allow_runner=True),
        "oaif": clean_checkout(oaif, OAIF_SOURCE),
        "studio": clean_checkout(studio, STUDIO_SOURCE),
    }
    # Keep the older reviewed contract bytes fixed while allowing additional
    # discovery, scope and CI material in the consolidated OAIF checkout.
    git(oaif, "merge-base", "--is-ancestor", OAIF_CONTRACT_REFERENCE, OAIF_SOURCE)
    contract_paths = (
        "registry/draft-interfaces.json",
        "specifications/draft-measurement-diagnostic-profiles.md",
        "conformance/measurement.py", "conformance/observation.py",
        "conformance/stateful.py",
        "test-vectors/draft-numeric-v1.json", "test-vectors/draft-binary32-v1.json",
    )
    for path in contract_paths:
        if git(oaif, "rev-parse", OAIF_CONTRACT_REFERENCE + ":" + path) != git(oaif, "rev-parse", OAIF_SOURCE + ":" + path):
            raise ValueError("original OAIF contract reference changed: " + path)
    zen = python_env(zarc, zarc=True)
    oen = python_env(oaif)
    suites = ["tests.simulation.test_oaif_review",
              "tests.simulation.test_oaif_host_review",
              "tests.simulation.test_oaif_collection_review",
              "tests.test_oaif_consumer_review"]
    call([sys.executable, "-m", "unittest", "-v", *suites], zarc, env=zen)
    call([node, "--test", "tests/oaif-review-inspection.test.mjs",
          "tests/oaif-review-panel.test.mjs"], studio)
    numeric = json.loads(call([sys.executable,
        zarc / "src/engineering/tooling/verification/check_oaif_numeric.py",
        "--zarc-root", zarc, "--oaif-root", oaif, "--cc", cc, "--cxx", cxx],
        zarc, env=zen, timeout=300))
    if numeric.get("status") != "PASS" or numeric.get("acceptance") != "NOT RUN":
        raise ValueError("unexpected numeric review result")
    governed = json.loads(call([sys.executable,
        zarc / "src/engineering/tooling/verification/check_oaif_governed_history.py",
        oaif], zarc, env=zen))
    if (governed.get("status") != "PASS" or governed.get("oaif_commit") != OAIF_SOURCE or
            governed.get("trace_cases") != 3 or governed.get("request_steps") != 32 or
            governed.get("accepted") != 21 or governed.get("refused") != 11 or
            governed.get("invalid_trace_cases") != 17 or
            governed.get("native_execution") != "NOT RUN" or
            governed.get("authorization") != "NOT_GRANTED" or
            governed.get("acceptance") != "NOT RUN" or governed.get("normative_admission") is not False):
        raise ValueError("unexpected governed lifecycle review result")
    graph_review = json.loads(call([node,
        zarc / "src/engineering/tooling/verification/check_oaif_provider_graph.mjs",
        oaif], zarc))
    if (graph_review.get("status") != "PASS" or
            graph_review.get("oaif_commit") != OAIF_SOURCE or
            graph_review.get("logic_cases") != 49 or graph_review.get("byte_cases") != 7 or
            graph_review.get("native_execution") != "NOT_RUN" or
            graph_review.get("authorization") != "NOT_GRANTED" or
            graph_review.get("normative_admission") is not False):
        raise ValueError("unexpected provider graph review result")
    evidence = []
    with TemporaryDirectory(prefix="oaif-consumer-review-") as directory:
        work = Path(directory)
        native, compatibility = native_checks(zarc, work, cc, cxx)
        provider_mapping = provider_mapping_checks(zarc, oaif, work, cc, node)
        graph_native = verify_native_graph(graph_review, zarc / "src/runtime/core",
            zarc / "src/engineering/tooling/verification/oaif_provider_graph_probe.c", cc, work)
        inventory = json.loads(call([sys.executable, "-c", PRODUCE, work], zarc, env=zen))
        if len(inventory) != 7:
            raise ValueError("incomplete producer inventory")
        for entry in inventory:
            path = work / (entry["name"]+".json")
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != entry["record_sha256"]:
                raise ValueError("producer record byte digest mismatch")
            record = json.loads(data)
            if record["target"]["commit"] != OAIF_CONTRACT_REFERENCE:
                raise ValueError("unexpected producer contract reference")
            if record["normative_admission"] is not False or record["acceptance"] != "NOT RUN":
                raise ValueError("review authority mismatch")
            upstream = json.loads(call([sys.executable, "-c", VALIDATE, path], oaif, env=oen))
            inspected = json.loads(call([node, studio / "tools/inspect-oaif-review.mjs",
                                         path, digest], studio))
            # Compare exactly the fields intended for Studio display.
            expected = []
            for row in record["records"]:
                expected.append({k: v for k, v in row.items()
                                 if k not in ("contract", "revision",
                                              "build_sha256", "configuration_sha256")})
            if (inspected["rows"] != expected or
                    inspected["source_record_sha256"] != digest or
                    inspected["row_count"] != len(expected) or
                    inspected["normative_admission"] is not False or
                    inspected["acceptance"] != "NOT RUN" or
                    inspected["portable_clock_order"] != "NOT ESTABLISHED" or
                    upstream["rows"] != len(expected)):
                raise ValueError("cross-repository review comparison failed")
            evidence.append({"case":entry["name"],"record_sha256":digest,**upstream})
    return {"schema":"zarc.oaif-consumer-review-report/1",
            "scope":"HOST_REVIEW_ONLY","revisions":revisions,
            "python_suites":suites,"native_suites":native,
            "studio_suite":"PASS","numeric":numeric,"cross_repository_cases":evidence,
            "native_compatibility_campaign":compatibility,
            "provider_mapping_review":provider_mapping,
            "governed_history_review":governed,
            "provider_graph_review":graph_review,
            "provider_graph_native_review":graph_native,
            "oaif_contract_reference":OAIF_CONTRACT_REFERENCE,
            "status":"PASS","acceptance":"NOT RUN","normative_admission":False,
            "independent_qualification":"NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zarc-root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--oaif-root", type=Path, required=True)
    parser.add_argument("--studio-root", type=Path, required=True)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--node", default="node")
    args = parser.parse_args()
    print(json.dumps(run(args.zarc_root.resolve(), args.oaif_root.resolve(),
                         args.studio_root.resolve(), args.cc, args.cxx, args.node), indent=2))


if __name__ == "__main__":
    main()
