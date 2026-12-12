# Virtual lab observation adapters

The product-side trace parser, range-checked signal derivation, logical grant inventory, and reference application adapter remain here. The native and model provenance and existing acceptance boundaries are unchanged.

Export a retained observation snapshot without requiring Studio or a browser:

    python3 simulation/virtual-lab/visualization/vehicle_observations.py --trace <out>/vehicle.jsonl --snapshot <out>/studio.json

The interactive table and 3D vehicle observation presentation are maintained separately in [ZARC-Studio PR #141](https://github.com/zarc-labs/ZARC-Studio/pull/141). On a trusted, clean ZARC checkout and a Studio checkout containing that migration, use Studio's `legacy/vehicle/vehicle_view.py` with the exact source commit and retained trace. The browser remains a read-only illustration, not vehicle CAD or measured physics. Product evidence generation and native role/model trace checks remain independent of Studio.

The P01 UART browser viewer was transferred to [ZARC-Studio PR #140](https://github.com/zarc-labs/ZARC-Studio/pull/140). Its product parser and snapshot export are in `../verification/p01_observations.py`. Historical audits and records are retained at their original revisions.
