# Generic synchronous co-simulation graph

WP34/35, IDC-15. The versioned graph declares component identities, model
identities, scalar input and output ports with units, step duration and
connection routes. The graph master resolves prior completed outputs for
all connections before advancing any participant. Cyclic graphs therefore
have an explicit one-step delay; no implicit solver iteration is claimed.
Externally supplied stimuli must exactly cover unconnected inputs. One
logical time authority advances all participants, and a participant failure
invalidates the entire run until reset. Completed records contain input
and output observations, graph digest and explicit acceptance NOT RUN.

The participant objects are trusted caller-provisioned implementations;
this master does not load arbitrary code, verify participant identity or
qualify third-party solvers. Generic SSP package execution, FMI3 scheduled
execution, parameter transforms, vector ports and physical timing remain
outside this scope. The existing native FMI fixtures remain separate.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_cosim_master -v`.
Candidate partial trace ZARC-ENG-013, ZARC-VER-014, ZARC-ADOPT-047.
