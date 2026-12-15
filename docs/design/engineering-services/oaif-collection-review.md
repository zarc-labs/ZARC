# Diagnostic collection review projection

Follow-up to ZARC #1295 and OAIF #92. The existing diagnostic collector
validates finite metadata, explicit capture loss and separately pinned clock
anchors; the existing review projection maps metadata to the OAIF draft
diagnostic profile. This increment composes them without changing either
contract or introducing a runtime OAIF dependency.

The caller supplies independent capture inventory, allocation, clock-anchor
and local-domain digests. The report retains original collection evidence
and source-local timestamps. Reference intervals and precedence remain in
the original collection result: portable metadata alone does not establish
clock calibration or distributed time order. Unknown loss stays unknown.
Grouped records are reordered only by source, epoch and local timestamp to
avoid confusing correlation-name ordering with capture chronology. The
existing collector has already checked source order and identity.

Run PYTHONPATH=src:. python -m unittest tests.simulation.test_oaif_collection_review -v.
Six test methods cover complete, missing, lost, overlapping, mismatched and
invalid inputs. No physical measurement, external publication or production
cutover; ZARC-SVC-008 and ZARC-CON-032 acceptance remains NOT RUN.
