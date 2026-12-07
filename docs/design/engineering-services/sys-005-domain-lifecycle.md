# ZARC-SYS-005 — candidate domain-lifecycle

Provides a bounded logical lifecycle registry keyed by domain and object identity. Each transition has exactly one named owner, an explicit decision reference, and an expected generation. Cross-domain identity collisions are independent, and denial, stale requests and invalid transitions leave state unchanged. Actual product transition authority, physical resource sequencing, VM/native service integration and independent approval remain open.
