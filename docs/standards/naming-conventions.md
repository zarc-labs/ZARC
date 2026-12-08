# Naming conventions

Status: first migration increment. The current layout does not yet match the target; migration must keep callers, imports, links, tests and CI coherent.

Apply these rules to all tracked paths and content. Use established toolchain conventions when they impose a filename, identifier or directory structure. Document any necessary exception with its exact path, reason and owner; an exception is not a blanket exclusion from review.

| Element | Rule | Example |
| --- | --- | --- |
| Documentation and ordinary directories | lowercase kebab-case | system-architecture.md |
| Python modules and packages | snake_case | signal_mapper.py |
| C/C++ source and headers | snake_case | vehicle_controller.cpp |
| Types and classes | PascalCase where appropriate | VehicleController |
| Functions and variables | snake_case in C/C++ and Python | read_vehicle_speed |
| Constants | UPPER_SNAKE_CASE | MAX_SIGNAL_COUNT |
| Boolean values | predicate names | is_connected |
| Configuration | descriptive name and native format | simulation-config.yaml |
| Tests | language/framework convention | test_vehicle_controller.py |
| Workflows and branches | action and subject | verify-architecture.yml |
| Web APIs | resource nouns, versioned when needed | /api/v1/vehicles |
| Vehicle signals | established COVESA VSS names where applicable | Vehicle.Speed |

Use standard filenames required by GitHub, Git, SPDX/REUSE, CMake, Zephyr and Python, including README.md, LICENSE, CMakeLists.txt, prj.conf and __init__.py. Preserve exact external protocol names and distinguish their semantics. The automated filename check permits root Git and project metadata names, README.md, CMakeLists.txt, the REUSE LICENSES directory and MIT.txt, version-number directories, Python package names, traceable ADR/DD/ICD/VIEW document IDs, H0/H1 test-case IDs in fixtures, and the Renode board-definition filename simulation/renode/nucleo_h743zi.repl. These formatting conventions do not exempt any file from content scanning.

The checker also enforces Python function and class declaration names and project-owned JSON Schema property names. Python private class names may have a leading underscore; required framework overrides such as unittest lifecycle methods and HTTP request handlers retain their defined names. JSON Schema property checks apply to project-owned schemas; external standard field names and versioned public contracts must be reviewed before changes. C/C++ and JavaScript source identifier conventions still require language-aware review.

## Repository layout

The target layout uses docs for overview, requirements, architecture, design, interfaces, safety, cybersecurity, verification, validation, traceability, deployment, maintenance, standards, diagrams and guides; src for product source; interfaces for API, signal, message and schema definitions; simulation for virtual ECUs, models, simulators, adapters and scenarios; tests for unit, integration, system, regression, performance, security, SIL and HIL tests; and config, examples, tools, scripts, deploy, reports and website as required. Python import package conventions and build system conventions take precedence over a physical directory spelling. Do not create empty placeholders or duplicate implementations.

The current layout must be migrated coherently with all callers, imports, build paths, links, tests, generated output and CI; this target layout is not a statement that migration is finished.

## SDLC documents

Use the following descriptive names when the corresponding document exists: concept-of-operations.md, product-requirements.md, stakeholder-requirements.md, system-requirements.md, system-architecture.md, software-requirements.md, software-architecture.md, software-detailed-design.md, interface-control.md, architecture-decisions.md, vehicle-signals.md, verification-validation-plan.md, software-test-plan.md, software-test-specification.md, software-test-report.md, requirements-traceability.csv, hara.md, functional-safety-concept.md, technical-safety-concept.md, tara.md, sbom.json, cybersecurity-concept.md, coding-guidelines.md, integration-guide.md, deployment-guide.md, user-guide.md, developer-guide.md, maintenance-plan.md, release-notes.md and glossary.md. These are project conventions, not Automotive SPICE mandates.

## Identifiers and migration

Use domain-specific stable identifiers. For new catalogs, use a namespace that is unique across the repository. Existing requirement families use `ZARC-<FAMILY>`; architecture records use `CAP`, `CMP`, `INT`, `ADR`, `DEP`, `RISK`, `CR`, `NFR` and `VIEW`. Do not create an unprefixed catalog that reuses `INT`, `ADR`, `SYS`, `SAF` or `SEC`; these prefixes already bind architecture or requirement families. New catalogs may use STK, SWR, SIM, COM, PERF, AI, UI, OPS, TC or DEF with a distinct catalog prefix. Existing requirement identifiers, architecture IDs and schema keys require a complete migration map and updated references if renamed; a changed requirements baseline requires coordinated publication, traceability and approval metadata. A textual improvement alone does not require renumbering a stable identifier.

Prefer clear website navigation such as Getting Started, Architecture, Documentation, Vehicle Simulation, Virtual ECUs, Vehicle Signals, Test Results, Developer Guide, API Reference and Roadmap. Labels must reflect available features and must not invent pages or implemented APIs.

Review every changed name together with the definition, usage, tests, documentation and any generated output. Do not rename external standard tokens or use a global text replacement where a name has multiple meanings.

GitHub's recognized `.github/PULL_REQUEST_TEMPLATE.md` and `.github/ISSUE_TEMPLATE.md` filenames follow the platform convention; their contents remain subject to every terminology and review rule.

### Native toolchain path conventions

The following exact path exceptions retain required upstream or build-system spellings. Owners below denote responsible maintenance workstreams, not an approval or a claimed independent review.

| Exact path | Reason | Maintenance owner |
| --- | --- | --- |
| `simulation/os-profiles/freertos-mps2/FreeRTOSConfig.h` | FreeRTOS kernel configuration include name | OS profile maintainers |
| `simulation/os-profiles/freertos-mps2/startup.S` | Uppercase assembly suffix selects compiler preprocessing | OS profile maintainers |
| `simulation/vehicle/ros-service/zarc_service_fixture_interfaces/srv/Exchange.srv` | ROS interface type name matches generated bindings | ROS service fixture maintainers |
| `simulation/vehicle/ros-service/zarc_service_fixture_interfaces` | Directory matches the declared ROS interface package name | ROS service fixture maintainers |
| `simulation/vehicle/ros-service/zarc_micro_service_peer` | Directory matches the declared ROS peer package name | ROS service fixture maintainers |

The checker still scans all file content. The directory exceptions require a matching package.xml name. Ordinary web assets follow lowercase kebab-case.
