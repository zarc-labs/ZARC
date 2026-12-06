"""Validate the bounded four-ECU virtual topology against its coverage matrix."""
# SPDX-License-Identifier: MIT

ROLES = ("sensor", "gateway", "body", "observer")
TARGET = "nucleo_h743zi"
PROVIDER = "renode-1.17.1"
SCENARIO = "DEMO-LIGHT-001"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(record, fields):
    require(type(record) is dict and set(record) == set(fields),
            "unknown or missing topology fields")


def unique_strings(values):
    require(type(values) is list and all(type(v) is str and v for v in values),
            "invalid list")
    require(len(values) == len(set(values)), "duplicate topology entry")
    return set(values)


def validate_topology(topology, coverage):
    """Admit only the existing native fixture; never infer execution or fidelity."""
    exact(topology, ("schema", "scenario", "provider", "ecus", "networks"))
    require(topology["schema"] == "zarc.fixture-ecu-topology/1"
            and topology["scenario"] == SCENARIO
            and topology["provider"] == PROVIDER, "unsupported fixture identity")
    require(type(coverage) is dict
            and {"schema", "scenario", "target", "provider", "capabilities"} <= coverage.keys(),
            "invalid coverage record")
    require(coverage["schema"] == "zarc.fixture-ecu-coverage/1"
            and coverage["scenario"] == SCENARIO
            and coverage["target"] == TARGET
            and coverage["provider"] == PROVIDER, "coverage identity mismatch")
    expected = {role: set() for role in ROLES}
    seen = set()
    require(type(coverage["capabilities"]) is list, "invalid coverage capability list")
    for entry in coverage["capabilities"]:
        require(type(entry) is dict and {"capability", "roles"} <= entry.keys(),
                "invalid coverage capability record")
        capability = entry["capability"]
        require(type(capability) is str and capability and capability not in seen,
                "invalid or duplicate capability")
        seen.add(capability)
        roles = unique_strings(entry["roles"])
        require(roles <= set(ROLES), "unknown coverage role")
        for role in roles:
            expected[role].add(capability)
    require(type(topology["ecus"]) is list and len(topology["ecus"]) == len(ROLES),
            "incorrect ECU inventory")
    allocated = set()
    for ecu in topology["ecus"]:
        exact(ecu, ("role", "target", "capabilities"))
        role = ecu["role"]
        require(type(role) is str and role in expected and role not in allocated,
                "unknown or duplicate ECU role")
        require(ecu["target"] == TARGET, "unsupported ECU target")
        require(unique_strings(ecu["capabilities"]) == expected[role],
                "capability allocation differs from fixture coverage")
        allocated.add(role)
    require(type(topology["networks"]) is list and len(topology["networks"]) == 1,
            "unsupported network inventory")
    bus = topology["networks"][0]
    exact(bus, ("id", "protocol", "members"))
    require(bus["id"] == "vehicle-canfd" and bus["protocol"] == "canfd",
            "unsupported network")
    require(unique_strings(bus["members"]) == set(ROLES),
            "network membership differs from fixture")
    require(all("canfd" in expected[role] for role in ROLES),
            "network capability missing")
    return {"scenario": SCENARIO, "provider": PROVIDER, "ecu_count": len(allocated),
            "network_count": 1, "configuration_check": "PASS",
            "execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
