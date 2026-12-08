# Multi-controller placement candidate

ZARC-ENG-032 / ZARC-SYS-002 / ZARC-PL-003. The controller placement
resolver composes the existing per-controller service manifests, validates
global component identity and declared placement authority, resolves local
and cross-controller dependency order, and checks physical resource aliases
against exclusive ownership or a declared broker/participant policy.

The move review evaluates each optional component placement against the same
admitted topology, returns constraint identity on refusal, and never changes
the admitted configuration. The declared resource and placement policies are
not authenticated approvals. A named broker is not physical arbitration
evidence. Cross-controller transport, runtime relocation, actual resource
enforcement, product budgets and independent evidence remain open.
