# ZARC-ADOPT-010: hardware lifecycle revision tracking

Candidate implementation for CMP-030, scope P, gate G2. The controlled
requirement calls for tracking silicon errata, stepping, board revisions,
vendor safety documentation and substitutions, with reviewed change impact
and regression evidence. This evaluator compares two bounded, explicitly
selected hardware inventories; it does not fetch or certify vendor documents.

## Inventory and change-review contract

The schema `zarc.hardware-inventory/1` binds target and configuration SHA-256,
board manufacturer/part/revision/design digest, and component records keyed by
stable board location. Each component declares manufacturer, part, stepping,
datasheet digest, errata catalog digest (or unavailable), individual erratum
dispositions and safety-document applicability. Unknown and open affected
errata, missing catalogs, unavailable or unreviewed safety documents block.
Not-affected, mitigated and safety-document exclusions require review
references. A catalog digest does not establish that the submitted list is
complete; a platform owner must reconcile it with the vendor's actual catalog.

The comparison derives changes for board/design, configuration, addition,
removal, substitution, stepping, and document/errata differences. Every
change requires an impact record and electrical, timing, software, safety,
and environmental regression evidence. This deliberately conservative
candidate does not waive domains for document-only changes. Physical
electrical, timing and environmental evidence is required for a candidate
complete review. HOST and SIL outcomes cannot substitute for those domains.

The `zarc.hardware-change-review/1` record identifies a reviewer, review ID,
decision and canonical change-set SHA-256. It carries change-keyed impact
digests and per-domain verdict, environment and artifact digest. Stale or
cross-target review inputs are refused. Missing or failed reviews,
unresolved errata and absent physical regressions block. Even a matching
review does not authenticate the reviewer or evidence; the output explicitly
denies substitution authority and retains acceptance NOT RUN.

## CLI and regression tests

From the checkout:

    PYTHONPATH=src:. python -m engineering.platform.hardware_lifecycle \
      --previous BASE.json --previous-sha256 BASE_PIN \
      --current CURRENT.json --current-sha256 CURRENT_PIN

The first evaluation produces the canonical change-set digest for an actual
accountable reviewer. Supply `--review REVIEW.json --review-sha256 REVIEW_PIN`
for reevaluation. File pins bind exact input bytes; canonical change-set
digests bind semantic inventory and derived changes. Exit status 1 indicates
blocked, 2 malformed, and 0 candidate review complete only.

Run `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_hardware_lifecycle -v`.
The existing engineering-services discovery workflow includes these synthetic
tests. No actual product change, vendor approval, calibrated instrument
measurement, independently governed decision or requirement acceptance is
represented by synthetic inputs. Controlled requirements remain unchanged.
