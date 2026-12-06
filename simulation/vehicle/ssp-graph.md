# SSP-bound synchronous graph

WP34, IDC-15. Selected flat SSP 1.0 metadata is compiled into the bounded
co-simulation graph. The selected profile explicitly refuses transformations,
parameter bindings, nested systems and unknown attributes/elements. Connector
identities, causalities, explicit scalar real units and complete declared
input/output coverage are required. Each approved caller-provisioned local
model factory is identified by the exact packaged FMU digest; model factories
are not independently authenticated and no packaged executable code is loaded.
Every component receives a distinct participant instance. Prior-output routing
is inherited from the graph master. This is executable selected SSP structure
binding, not generic native SSP or schema conformance. Native FMI fixtures
remain separate; unsupported native evidence remains open.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_ssp_graph -v`.
Candidate partial trace ZARC-VER-014, ZARC-ENG-013.
