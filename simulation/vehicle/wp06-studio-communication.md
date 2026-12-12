# WP06 Studio communication observation — partial integration candidate

Scope: ST-055–ST-068. This change does not close the work package or change
frozen requirements. It adds a read-only completed communication projection
to the existing integrated reference Studio. Host datagrams are still not
automotive frames.

Run from repository root:
```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_studio
PYTHONPATH=src:. python -m engineering.simulation.reference_studio --communication-profile functional-reference
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -p 'test_studio_communication.py' -v
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -p 'test_reference_integrated_studio.py' -v
```

The optional profile reuses communication_console.observations as a separate
bounded functional scenario. It does not route whole-vehicle graph traffic
through a protocol provider. The monitor uses the existing independently
verified host transcript; the frame-end timestamp is logical, not a measured
arrival time. In-memory mode has no datagram transcript. The read-only
/communication route exports a canonical report and digest only after
successful completion. Neither a digest nor a selected profile proves
physical execution, authenticity, interoperability or acceptance.

| ST | Candidate contribution and remaining work |
| --- | --- |
| 055 | Existing SocketCAN candidate inventoried; actual graph-level CAN/CAN FD provider integration open. |
| 056 | CAN XL candidate and scope displayed; dedicated virtual provider selection/execution open. |
| 057 | Separate functional LIN scenario; scheduled/PTY integration open. |
| 058 | FlexRay/SIL Kit candidate assessed; provider event integration open. |
| 059 | Separate functional Ethernet scenario; native Ethernet/TSN integration open. |
| 060 | ISO-TP candidate assessed; transport integration open. |
| 061 | J1939, CANopen and ISOBUS candidates assessed; provider integration open. |
| 062 | Existing graph port and unit declarations reused; configurable message/signal database open. |
| 063 | Completed local datagram inspection; recorded automotive capture integration open. |
| 064 | Logical frame time and independent functional clock scopes; synchronization visualization open. |
| 065 | Separate functional loss and expiry observations; protocol-specific errors open. |
| 066 | Allocated gateway chains and hop identifiers in exported observations; actual gateway bus observation open. |
| 067 | Host-only digest-bound JSON export; protocol-specific evidence exports open. |
| 068 | Unit and integrated Studio regression tests authored; provider campaign execution and CI verification open. |

Existing protocol implementations and dedicated workflows are not changed.
No external vehicle, physical interface configuration or reverse authority.
