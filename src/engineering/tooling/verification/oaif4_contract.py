# SPDX-License-Identifier: Apache-2.0
"""ZARC's offline OAIF release contract command."""
import argparse
import json
from pathlib import Path
import sys
from engineering.integration.oaif4 import ConsumerContract, Refusal, read_bounded, verify_corpus, verify_source_tree


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate OAIF declarations and typed values offline; no provider execution.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "canonical", "admit"):
        command = sub.add_parser(name)
        command.add_argument("contract", type=Path)
        command.add_argument("--source-sha256")
        if name == "admit":
            command.add_argument("interaction")
            command.add_argument("role")
            command.add_argument("value", type=Path)
            command.add_argument("--declaration-sha256", required=True)
    campaign = sub.add_parser("check-release")
    campaign.add_argument("oaif_root", type=Path)
    campaign.add_argument("corpus", type=Path)
    campaign.add_argument("--studio-root", type=Path, help="check the generated Studio source copies against the same OAIF pin")
    args = parser.parse_args(argv)
    try:
        if args.command == "check-release":
            result = verify_corpus(verify_source_tree(args.oaif_root), read_bounded(args.corpus))
            if args.studio_root is not None:
                from engineering.integration.oaif4.snapshot import check_studio_snapshot
                result["studio_generated_modules"] = check_studio_snapshot(args.oaif_root, args.studio_root)
        else:
            contract = ConsumerContract(read_bounded(args.contract), source_sha256=args.source_sha256)
            if args.command == "canonical":
                sys.stdout.buffer.write(contract.canonical_bytes() + b"\n")
                return 0
            result = contract.inspect() if args.command == "inspect" else contract.admit(
                args.interaction, args.role, read_bounded(args.value),
                declaration_sha256=args.declaration_sha256
            )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (Refusal, OSError, TypeError, ValueError, RecursionError) as error:
        print(json.dumps({"status": "REFUSED", "reason": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
