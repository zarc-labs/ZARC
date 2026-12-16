# Terminology Compliance Register

**Revision:** 2026-12-16
**Scope:** ZARC repository, main branch
**Audit source:** `python -m engineering publication check-terminology --enforce --out build/terminology-audit.json`
**Pinned revision:** `9b8d306a2a410421c0cf31d96795259f9c6de06c`
**Worktree:** CLEAN

## 1. Current audit state

| Metric | Value |
|---|---|
| Tracked files | 2,456 |
| Extracted files | 2,455 |
| Extraction errors | 1 (`assets/blob.bin`-style binary member) |
| Total findings | 25,547 |
| Unresolved findings | 24,399 |
| Review status | INCOMPLETE |
| Semantic review complete | false |

### Findings by review action

| Action | Count |
|---|---|
| context-review | 24,399 |
| acronym-review | 939 |
| predicate-review | 181 |
| identifier-review | 27 |
| review | 1 |

The enforcement gate fails on `avoid` and `review` policy terms and on incomplete extraction. It does not establish completed contextual dispositions, acronym introductions, boolean predicate names, heuristic constant/variable names, or semantic/visual review.

## 2. Classification categories

Every finding must be classified into one of the following categories before it is accepted as a defect or closed as a non-defect:

- Valid controlled terminology
- Standard industry terminology
- External interface compatibility
- Third-party material
- Historical evidence
- Generated content
- Internal naming defect
- Ambiguous terminology
- Duplicate concept
- Obsolete terminology
- Documentation inconsistency
- Justified exception

## 3. Identifier-review dispositions (27 candidates)

The following identifier candidates were reviewed against the classification categories. One test-fixture naming candidate (`masterChannelList`) is classified provisionally as a low-priority internal naming defect; the remaining entries are proposed compatibility, standard-terminology or exception dispositions. Accountable review remains pending.

| Path | Term | Disposition | Rationale |
|---|---|---|---|
| `src/engineering/simulation/communication_capture.py:81` | `do_HEAD` | External interface compatibility | `http.server.BaseHTTPRequestHandler` method name |
| `src/engineering/simulation/communication_ipc.py:85,114` | `Empty` | Standard industry terminology | protobuf empty-message convention |
| `src/engineering/simulation/communication_ipc.py:85,114` | `BytesValue` | Standard industry terminology | protobuf bytes wrapper convention |
| `src/engineering/simulation/communication_rest.py:51,56` | `do_HEAD`, `do_POST`, `do_PUT`, `do_PATCH`, `do_DELETE`, `do_OPTIONS` | External interface compatibility | `http.server.BaseHTTPRequestHandler` method names |
| `src/engineering/simulation/service_ipc.py:286,321` | `BytesValue` | Standard industry terminology | protobuf bytes wrapper convention |
| `src/engineering/simulation/service_ros.py:23,37` | `Context`, `Exchange`, `SingleThreadedExecutor` | External interface compatibility | ROS 2 / `rclpy` API terminology |
| `src/engineering/simulation/service_web.py:111` | `do_GET`, `do_POST`, `do_DELETE` | External interface compatibility | `http.server.BaseHTTPRequestHandler` method names |
| `src/engineering/tooling/publication/check_terminology.py:312` | `_REGISTER` | Justified exception | module-private registration constant |
| `tests/local_exchange/test_studio_native_recording.py:157` | `masterChannelList` | Internal naming defect (low priority) | test-fixture attribute; rename deferred to avoid churn without functional impact |
| `tests/simulation/test_communication_ipc.py:60` | `Empty`, `BytesValue` | Standard industry terminology | protobuf message conventions in test fixtures |
| `tests/test_assessment_reconciliation.py:46` | `CalledProcessError` | Standard industry terminology | `subprocess` exception class |

## 4. Next actions

1. **Acronym review (939 candidates):** classify against the controlled vocabulary in `docs/standards/terminology.json`; introduce a regression allowlist only for confirmed standard/external acronyms.
2. **Predicate review (181 candidates):** review boolean predicate names for clarity and consistency; correct confirmed defects incrementally.
3. **Context review (24,399 candidates):** batch by directory and policy term; do not create blanket exceptions merely to pass verification.
4. **Automated regression:** once a category is fully dispositioned, add a targeted check that fails only on newly introduced, unclassified instances.

No owner acceptance is claimed. This register records current candidate classifications and does not substitute for the accountable review required by the enforcement gate.