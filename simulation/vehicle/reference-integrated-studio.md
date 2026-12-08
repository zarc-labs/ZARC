# Integrated local communication and observation Studio

The default Studio command now runs the compiled host fixture through actual
private local datagram socketpairs. The completed transcript is independently
compared against every observed connected input, sequence and allocated hop;
only then are the transport evidence digest and totals shown. Intermediate
frames have no final transport verdict. The existing read-only 3D projection
and ECU inspector consume the same completed frames. Use `--in-memory` to
select the original functional transport explicitly.

Run `PYTHONPATH=src:. python -m engineering.simulation.reference_studio`.
The selected host fixture is not a native target or physical vehicle, and the
local datagrams are not automotive protocol frames. No reverse authority,
physical correlation, target execution, wire qualification or acceptance.
