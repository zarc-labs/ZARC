# ZARC-SVC-005 — candidate reject new snapshot and request work during quiescence

Makes the existing snapshot admission boundary check both endpoints and source resource ownership before clock sampling or route mutation. Existing ordinary queue and request gates remain default-deny. Native regression tests exercise destination and source quiescence, refusal without unrelated route invalidation, independent queued work and explicit resume. No operational maintenance exception is selected in this fixture; approved product exceptions and native acceptance remain separate.
