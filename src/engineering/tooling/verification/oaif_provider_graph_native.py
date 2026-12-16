# SPDX-License-Identifier: Apache-2.0
"""Verify detached synthetic graph requests against native previews, never activate providers."""
import subprocess


def verify_native_graph(report, core, probe, cc, work):
    ids = ("app", "core", "telemetry", "spare")
    deps = {"app": {"core", "telemetry"}, "core": set(),
            "telemetry": {"core"}, "spare": set()}
    closure = {"app": {"app", "core", "telemetry"}, "core": {"core"},
               "telemetry": {"core", "telemetry"}, "spare": {"spare"}}
    fields = ("peer", "version", "direction", "role_mask", "mandatory",
              "realized", "limit", "semantics")
    plans = report["native_plans"]
    if (report.get("status") != "PASS" or report.get("authorization") != "NOT_GRANTED"
            or report.get("normative_admission") is not False
            or report.get("native_execution") != "NOT_RUN"
            or [p["root_mask"] for p in plans] != list(range(1, 16))):
        raise ValueError("unexpected synthetic graph inventory")
    executable = work / "oaif-provider-graph-probe"
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic",
                    "-Werror", "-fsanitize=undefined", "-fno-sanitize-recover=all",
                    "-I"+str(core / "include"), "-I"+str(core / "tests"),
                    str(core / "src/service_descriptor.c"), str(core / "src/interop_profile.c"),
                    str(probe), "-o", str(executable)], check=True, timeout=60)
    rows = checks = 0
    for plan in plans:
        expected = set().union(*(closure[name] for i, name in enumerate(ids)
                                 if plan["root_mask"] & (1 << i)))
        seen = set()
        for item in plan["native_requests"]:
            name = item["contract"]
            if name not in expected or name in seen or not deps[name] <= seen:
                raise ValueError("unexpected dependency order or closure")
            version = ids.index(name) + 1
            mask = 2147483648 if name == "telemetry" else 1
            request = item["request"]
            values = [request["expected"][k] for k in fields] + [request["roles"], request["direction"]]
            if values != [4, version, 2, 3, mask, mask, 16, version, 3, 2] or item["feature_mask"] != mask:
                raise ValueError("unexpected native fixture mapping")
            cases = [
                (values, "PREVIEW_ONLY states=3"),
                (values[:7] + [99] + values[8:], "REFUSED identity states=3"),
                (values[:8] + [4, 2], "REFUSED role states=3"),
                (values[:9] + [1], "REFUSED direction states=3"),
            ]
            for args, result in cases:
                actual = subprocess.run([str(executable), *map(str, args)], check=True,
                                        capture_output=True, text=True, timeout=10)
                if actual.stdout.strip() != result or actual.stderr:
                    raise ValueError("native graph preview mismatch")
                checks += 3
            rows += 1
            seen.add(name)
        if seen != expected:
            raise ValueError("incomplete native graph closure")
    if rows != 42 or checks != 504:
        raise ValueError("incomplete native graph campaign")
    return {"status": "PASS", "root_subsets": 15, "native_rows": rows,
            "native_preview_checks": checks, "authorization": "NOT_GRANTED",
            "normative_admission": False, "live_execution": "NOT RUN"}
